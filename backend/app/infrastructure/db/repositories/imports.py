"""Importbatches, staging-rækker, issues og katalogafgørelser (02 `import_*`; IMP-010)."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import func, insert, select, update

from app.infrastructure.db.enums import (
    ImportCatalogDecision,
    ImportCatalogType,
    ImportIssueSeverity,
    ImportStatus,
)
from app.infrastructure.db.models import (
    ImportBatch,
    ImportCatalogResolution,
    ImportIssue,
    ImportStagingRow,
    RiskCategory,
    RiskObjective,
)
from app.infrastructure.db.tenant_session import TenantSession

SHEET_TYPE_RISKS = "risks"
SHEET_TYPE_ACTIONS = "actions"


@dataclass(frozen=True, slots=True)
class BatchRecord:
    id: uuid.UUID
    unit_id: uuid.UUID
    filename: str
    content_sha256: str
    status: ImportStatus
    risk_count: int
    action_count: int
    draft_count: int
    warning_count: int
    error_count: int
    expires_at: datetime
    created_at: datetime
    created_by: uuid.UUID


@dataclass(frozen=True, slots=True)
class StagingRecord:
    sheet_type: str
    row_number: int
    data: dict[str, Any]


@dataclass(frozen=True, slots=True)
class IssueRecord:
    severity: ImportIssueSeverity
    sheet: str | None
    row: int | None
    column: str | None
    code: str
    message: str


@dataclass(frozen=True, slots=True)
class NewBatch:
    unit_id: uuid.UUID
    filename: str
    content_sha256: str
    risk_count: int
    action_count: int
    draft_count: int
    warning_count: int
    error_count: int


@dataclass(frozen=True, slots=True)
class CatalogItem:
    id: uuid.UUID
    name: str
    unit_id: uuid.UUID | None


class ImportRepository:
    def __init__(self, tx: TenantSession) -> None:
        self._tx = tx

    @property
    def _tenant_id(self) -> uuid.UUID:
        return self._tx.scope.tenant_id

    async def create_batch(self, batch: NewBatch, created_by: uuid.UUID) -> uuid.UUID:
        stmt = (
            insert(ImportBatch)
            .values(
                tenant_id=self._tenant_id,
                unit_id=batch.unit_id,
                filename=batch.filename,
                content_sha256=batch.content_sha256,
                status=ImportStatus.VALIDATED,
                risk_count=batch.risk_count,
                action_count=batch.action_count,
                draft_count=batch.draft_count,
                warning_count=batch.warning_count,
                error_count=batch.error_count,
                created_by=created_by,
            )
            .returning(ImportBatch.id)
        )
        return (await self._tx.session.execute(stmt)).scalar_one()

    async def add_staging_rows(
        self, batch_id: uuid.UUID, rows: Sequence[tuple[str, int, str | None, dict[str, Any]]]
    ) -> None:
        if not rows:
            return
        await self._tx.session.execute(
            insert(ImportStagingRow),
            [
                {
                    "tenant_id": self._tenant_id,
                    "import_batch_id": batch_id,
                    "sheet_type": sheet_type,
                    "row_number": row_number,
                    "import_reference": reference,
                    "normalized_data": data,
                }
                for sheet_type, row_number, reference, data in rows
            ],
        )

    async def add_issues(self, batch_id: uuid.UUID, issues: Sequence[IssueRecord]) -> None:
        if not issues:
            return
        await self._tx.session.execute(
            insert(ImportIssue),
            [
                {
                    "tenant_id": self._tenant_id,
                    "import_batch_id": batch_id,
                    "severity": issue.severity,
                    "sheet_name": issue.sheet,
                    "row_number": issue.row,
                    "column_name": issue.column,
                    "issue_code": issue.code,
                    "message": issue.message,
                }
                for issue in issues
            ],
        )

    async def get_batch(self, batch_id: uuid.UUID, *, lock: bool = False) -> BatchRecord | None:
        stmt = select(ImportBatch).where(
            ImportBatch.tenant_id == self._tenant_id, ImportBatch.id == batch_id
        )
        if lock:
            stmt = stmt.with_for_update()
        row = (await self._tx.session.execute(stmt)).scalar_one_or_none()
        if row is None:
            return None
        return BatchRecord(
            id=row.id,
            unit_id=row.unit_id,
            filename=row.filename,
            content_sha256=row.content_sha256,
            status=ImportStatus(row.status),
            risk_count=row.risk_count,
            action_count=row.action_count,
            draft_count=row.draft_count,
            warning_count=row.warning_count,
            error_count=row.error_count,
            expires_at=row.expires_at,
            created_at=row.created_at,
            created_by=row.created_by,
        )

    async def staging_rows(self, batch_id: uuid.UUID) -> list[StagingRecord]:
        stmt = (
            select(
                ImportStagingRow.sheet_type,
                ImportStagingRow.row_number,
                ImportStagingRow.normalized_data,
            )
            .where(
                ImportStagingRow.tenant_id == self._tenant_id,
                ImportStagingRow.import_batch_id == batch_id,
            )
            .order_by(ImportStagingRow.sheet_type.desc(), ImportStagingRow.row_number)
        )
        rows = (await self._tx.session.execute(stmt)).all()
        return [StagingRecord(r.sheet_type, r.row_number, dict(r.normalized_data)) for r in rows]

    async def issues(self, batch_id: uuid.UUID) -> list[IssueRecord]:
        stmt = (
            select(ImportIssue)
            .where(
                ImportIssue.tenant_id == self._tenant_id,
                ImportIssue.import_batch_id == batch_id,
            )
            .order_by(ImportIssue.id)
        )
        return [
            IssueRecord(
                severity=ImportIssueSeverity(i.severity),
                sheet=i.sheet_name,
                row=i.row_number,
                column=i.column_name,
                code=i.issue_code,
                message=i.message,
            )
            for i in (await self._tx.session.execute(stmt)).scalars()
        ]

    async def completed_duplicate_exists(
        self, unit_id: uuid.UUID, content_sha256: str, *, exclude: uuid.UUID | None = None
    ) -> bool:
        """IMP-012/F9-08: samme filindhold er tidligere importeret til samme enhed."""
        stmt = select(ImportBatch.id).where(
            ImportBatch.tenant_id == self._tenant_id,
            ImportBatch.unit_id == unit_id,
            func.lower(ImportBatch.content_sha256) == content_sha256.lower(),
            ImportBatch.status == ImportStatus.COMPLETED,
        )
        if exclude is not None:
            stmt = stmt.where(ImportBatch.id != exclude)
        return (await self._tx.session.scalar(stmt.limit(1))) is not None

    async def mark_completed(
        self, batch_id: uuid.UUID, *, risk_count: int, action_count: int, draft_count: int
    ) -> None:
        now = func.now()
        await self._tx.session.execute(
            update(ImportBatch)
            .where(ImportBatch.tenant_id == self._tenant_id, ImportBatch.id == batch_id)
            .values(
                status=ImportStatus.COMPLETED,
                confirmed_at=now,
                completed_at=now,
                risk_count=risk_count,
                action_count=action_count,
                draft_count=draft_count,
            )
        )

    async def add_resolution(
        self,
        batch_id: uuid.UUID,
        catalog_type: ImportCatalogType,
        source_value: str,
        decision: ImportCatalogDecision,
        *,
        matched_id: uuid.UUID | None,
        created_local_id: uuid.UUID | None,
        resolved_by: uuid.UUID,
    ) -> None:
        is_objective = catalog_type is ImportCatalogType.RISK_OBJECTIVE
        await self._tx.session.execute(
            insert(ImportCatalogResolution).values(
                tenant_id=self._tenant_id,
                import_batch_id=batch_id,
                catalog_type=catalog_type,
                source_value=source_value,
                decision=decision,
                matched_objective_id=matched_id if is_objective else None,
                matched_category_id=None if is_objective else matched_id,
                created_local_id=created_local_id,
                resolved_by=resolved_by,
            )
        )

    async def valid_catalog_items(
        self, model: type[RiskObjective] | type[RiskCategory], unit_id: uuid.UUID
    ) -> list[CatalogItem]:
        """IMP-014: aktive tenantposter og aktive lokale poster for den valgte enhed."""
        stmt = select(model.id, model.name, model.unit_id).where(
            model.tenant_id == self._tenant_id,
            model.is_active.is_(True),
            (model.unit_id.is_(None)) | (model.unit_id == unit_id),
        )
        return [CatalogItem(r.id, r.name, r.unit_id) for r in await self._tx.session.execute(stmt)]
