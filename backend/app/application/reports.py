"""Synkron PDF/PPTX-rapport (04 `createRiskReport`; 01 §18; UX-015; F10-01–F10-14).

Forløb:
1. Én `REPEATABLE READ`-transaktion (F10-05): synlig enhed (ellers 404, F10-04), gældende matrix
   (ellers 409), grænse for antal risici (ellers 409, F10-13), snapshot til en uforanderlig
   `Report`, audit `report.generated` (kun metadata, F10-07) og idempotensnøgle (F10-06).
2. Efter commit renderes filen af samme `Report` – Chromium/python-pptx holder ingen
   databaseforbindelse. Ingen worker, kø, jobtabel eller gemt rapportartefakt (SYNC-001/002).

Ved gentagelse af samme `Idempotency-Key` og payload genereres filen igen af et nyt snapshot
uden ny auditpost; en anden payload giver 409 (F10-06).
"""

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from app.application.audit import correlation_reference
from app.application.idempotency import IdempotentRequest, JsonBody, run_idempotent
from app.application.tenant_context import TenantContextFactory
from app.application.units import load_visible_unit
from app.domain.errors import ConflictError
from app.domain.identity import EntraIdentity
from app.domain.reports import (
    DEFAULT_PRIMARY_COLOR,
    MEDIA_TYPES,
    Language,
    Report,
    ReportBranding,
    ReportFormat,
    ReportMatrix,
    ReportUnit,
    content_disposition,
    report_file_name,
)
from app.domain.risks import NoEffectiveMatrixError
from app.infrastructure.db.enums import MatrixDimension, UnitType
from app.infrastructure.db.repositories.audit import append_audit_event
from app.infrastructure.db.repositories.dashboard import DashboardRepository
from app.infrastructure.db.repositories.matrix import MatrixRepository, MatrixVersionRecord
from app.infrastructure.db.repositories.reports import ReportRepository
from app.infrastructure.db.repositories.tenants import TenantConfigRepository
from app.infrastructure.db.tenant_session import TenantSession
from app.infrastructure.reports.pdf import render_pdf
from app.infrastructure.reports.pptx import render_pptx

ACTION_REPORT_GENERATED = "report.generated"
OBJECT_UNIT = "organizational_unit"
SNAPSHOT_ISOLATION = "REPEATABLE READ"


class ReportTooLargeError(ConflictError):
    default_message = "The unit has more risks than a single report can contain"


@dataclass(frozen=True, slots=True)
class ReportLimits:
    max_risks: int
    render_timeout_seconds: float


@dataclass(frozen=True, slots=True)
class GeneratedReport:
    content: bytes
    media_type: str
    content_disposition: str
    replayed: bool


Renderer = Callable[[Report, ReportLimits], Awaitable[bytes]]


async def _render_pdf(report: Report, limits: ReportLimits) -> bytes:
    return await render_pdf(report, timeout_seconds=limits.render_timeout_seconds)


async def _render_pptx(report: Report, limits: ReportLimits) -> bytes:
    return render_pptx(report)


RENDERERS: dict[ReportFormat, Renderer] = {
    ReportFormat.PDF: _render_pdf,
    ReportFormat.PPTX: _render_pptx,
}


def report_now() -> datetime:
    return datetime.now(UTC)


def _matrix(record: MatrixVersionRecord, language: Language) -> ReportMatrix:
    def labels(dimension: MatrixDimension) -> dict[int, str]:
        return {
            level.level: level.label_da if language == "da" else level.label_en
            for level in record.levels
            if level.dimension == dimension
        }

    return ReportMatrix(
        version_no=record.version_no,
        probability_labels=labels(MatrixDimension.PROBABILITY),
        impact_labels=labels(MatrixDimension.IMPACT),
        cells={(p, i): str(zone).upper() for p, i, zone in record.cells},
    )


class ReportService:
    def __init__(
        self,
        contexts: TenantContextFactory,
        limits: ReportLimits,
        renderers: dict[ReportFormat, Renderer] | None = None,
    ) -> None:
        self._contexts = contexts
        self._limits = limits
        self._renderers = renderers or RENDERERS

    async def generate(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        unit_type: UnitType,
        unit_id: uuid.UUID,
        request: IdempotentRequest,
        report_format: ReportFormat,
        language: Language,
    ) -> GeneratedReport:
        report: Report | None = None
        async with self._contexts.open(
            identity, selected_tenant_id, isolation_level=SNAPSHOT_ISOLATION
        ) as (tx, principal):
            unit = await load_visible_unit(tx, principal, unit_type, unit_id)
            report = await self._snapshot(
                tx, unit.id, unit.unit_type, unit.code, unit.name, language
            )
            snapshot = report

            async def mutate() -> tuple[int, JsonBody]:
                correlation_id, request_id = correlation_reference()
                metadata: JsonBody = {
                    "format": report_format.value,
                    "language": language,
                    "riskCount": len(snapshot.risks),
                    "fileName": report_file_name(
                        language,
                        snapshot.unit.code,
                        snapshot.generated_at.date(),
                        report_format,
                        ascii_only=True,
                    ),
                }
                await append_audit_event(
                    tx,
                    actor_user_id=principal.user_id,
                    action_type=ACTION_REPORT_GENERATED,
                    object_type=OBJECT_UNIT,
                    object_id=unit.id,
                    before=None,
                    after=metadata,
                    correlation_id=correlation_id,
                    request_id=request_id,
                    unit_id=unit.id,
                )
                return 200, metadata

            outcome = await run_idempotent(tx, request, principal.user_id, mutate)
        content = await self._renderers[report_format](report, self._limits)
        return GeneratedReport(
            content=content,
            media_type=MEDIA_TYPES[report_format],
            content_disposition=content_disposition(
                language, report.unit.code, report.generated_at.date(), report_format
            ),
            replayed=outcome.replayed,
        )

    async def _snapshot(
        self,
        tx: TenantSession,
        unit_id: uuid.UUID,
        unit_type: UnitType,
        code: str,
        name: str,
        language: Language,
    ) -> Report:
        matrix_version_id = await DashboardRepository(tx).effective_matrix_version_id(unit_id)
        if matrix_version_id is None:
            raise NoEffectiveMatrixError()
        matrix = await MatrixRepository(tx).load(matrix_version_id)
        if matrix is None:
            raise NoEffectiveMatrixError()
        repo = ReportRepository(tx)
        if await repo.count(unit_id) > self._limits.max_risks:
            raise ReportTooLargeError()
        tenant = await TenantConfigRepository(tx).get()
        return Report(
            language=language,
            generated_at=report_now(),
            unit=ReportUnit(unit_type=unit_type.value.upper(), code=code, name=name),
            branding=ReportBranding(
                tenant_name=tenant.name if tenant else "",
                primary_color=(tenant.primary_color if tenant else None) or DEFAULT_PRIMARY_COLOR,
            ),
            matrix=_matrix(matrix, language),
            risks=await repo.risks(unit_id, matrix_version_id),
        )
