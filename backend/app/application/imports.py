"""Synkron Excel-import: skabelon, preview, hent preview og atomisk bekræftelse (06 Fase 9).

- Preview (SYNC-001, CR-2026-12-03): validerer filen og gemmer normaliserede staging-rækker og
  issues i én transaktion. Ingen forretningsdata oprettes, og filen gemmes ikke.
- Confirm (IMP-006/IMP-008): læser staging-rækkerne (ikke browserdata), opløser kataloger og
  opretter risici, vurderinger, handlinger og lokale katalogposter i én transaktion. Enhver fejl
  ruller hele batchen tilbage.

Adgang (F9-*): enheden skal være synlig (ellers 404), og kalderen skal kunne arbejde i enheden
(TENANT_ADMIN eller aktivt medlem; ellers 403). Batches fra en anden tenant er usynlige (RLS → 404).
"""

import hashlib
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from app.application.actions import action_snapshot
from app.application.assessments import assessment_snapshot
from app.application.audit import (
    ACTION_MITIGATING_ACTION_CREATED,
    ACTION_RISK_ACTIVATED,
    ACTION_RISK_ASSESSMENT_SAVED,
    ACTION_RISK_CATEGORY_CREATED,
    ACTION_RISK_CREATED,
    ACTION_RISK_OBJECTIVE_CREATED,
    ACTION_RISK_STATUS_CHANGED,
    OBJECT_MITIGATING_ACTION,
    OBJECT_RISK,
    OBJECT_RISK_ASSESSMENT,
    OBJECT_RISK_CATEGORY,
    OBJECT_RISK_OBJECTIVE,
    correlation_reference,
)
from app.application.catalogs import CatalogKind as CatalogServiceKind
from app.application.catalogs import catalog_snapshot
from app.application.idempotency import (
    IdempotentRequest,
    JsonBody,
    MutationResponse,
    run_idempotent,
)
from app.application.risks import snapshot as risk_snapshot
from app.application.tenant_context import TenantContextFactory
from app.application.units import load_visible_unit
from app.domain.actions import Status as ActionStatus
from app.domain.actions import completed_at_for
from app.domain.errors import (
    ConflictError,
    FieldIssue,
    NotFoundError,
    RequestValidationFailedError,
)
from app.domain.identity import EntraIdentity
from app.domain.imports import (
    IMPORT_RATIONALE,
    SHEET_ACTIONS,
    ActionRow,
    CatalogCandidate,
    CatalogKind,
    CatalogMatch,
    Issue,
    IssueCode,
    RiskRow,
    Severity,
    actions_for,
    catalog_issues,
    count_errors,
    match_catalog,
    normalize,
    target_actions,
)
from app.domain.policy import Principal, require_unit_work
from app.domain.risks import NoEffectiveMatrixError
from app.infrastructure.db.enums import (
    ActionScope,
    AssessmentType,
    ImportCatalogDecision,
    ImportCatalogType,
    ImportIssueSeverity,
    ImportStatus,
    RiskStatus,
    UnitType,
)
from app.infrastructure.db.enums import ActionStatus as DbActionStatus
from app.infrastructure.db.models import RiskCategory, RiskObjective
from app.infrastructure.db.repositories.actions import ActionRepository, NewAction
from app.infrastructure.db.repositories.assessments import AssessmentRepository, RatingInput
from app.infrastructure.db.repositories.audit import append_audit_event
from app.infrastructure.db.repositories.catalogs import CatalogRepository, NewCatalogItem
from app.infrastructure.db.repositories.imports import (
    SHEET_TYPE_ACTIONS,
    SHEET_TYPE_RISKS,
    BatchRecord,
    ImportRepository,
    IssueRecord,
    NewBatch,
)
from app.infrastructure.db.repositories.risks import NewRisk, RiskRepository
from app.infrastructure.db.repositories.units import UnitRepository
from app.infrastructure.db.repository import CasOutcome
from app.infrastructure.db.tenant_session import TenantSession
from app.infrastructure.excel.reader import parse_workbook
from app.infrastructure.excel.safety import UploadLimits, check_upload
from app.infrastructure.excel.template import build_template

ACTION_IMPORT_PREVIEWED = "import_batch.previewed"
ACTION_IMPORT_COMPLETED = "import_batch.completed"
OBJECT_IMPORT_BATCH = "import_batch"

_CATALOG_MODELS: Mapping[CatalogKind, type[RiskObjective] | type[RiskCategory]] = {
    CatalogKind.OBJECTIVE: RiskObjective,
    CatalogKind.CATEGORY: RiskCategory,
}
_CATALOG_TYPES: Mapping[CatalogKind, ImportCatalogType] = {
    CatalogKind.OBJECTIVE: ImportCatalogType.RISK_OBJECTIVE,
    CatalogKind.CATEGORY: ImportCatalogType.RISK_CATEGORY,
}
_RESOLUTION_PATHS: Mapping[CatalogKind, str] = {
    CatalogKind.OBJECTIVE: "body.objectiveResolutions",
    CatalogKind.CATEGORY: "body.categoryResolutions",
}


@dataclass(frozen=True, slots=True)
class ImportLimits:
    upload: UploadLimits
    max_risks: int
    max_actions: int


@dataclass(frozen=True, slots=True)
class PreviewRecord:
    batch: BatchRecord
    risks: Sequence[RiskRow]
    issues: Sequence[IssueRecord]
    unknown_objectives: Sequence[str]
    unknown_categories: Sequence[str]
    is_duplicate: bool
    can_confirm: bool


@dataclass(frozen=True, slots=True)
class CatalogResolutionInput:
    source_value: str
    resolution: str  # MAP_EXISTING | CREATE_LOCAL
    target_id: uuid.UUID | None


@dataclass(frozen=True, slots=True)
class ConfirmInput:
    accept_duplicate: bool
    objective_resolutions: Sequence[CatalogResolutionInput]
    category_resolutions: Sequence[CatalogResolutionInput]


@dataclass(frozen=True, slots=True)
class ImportResultRecord:
    batch_id: uuid.UUID
    created_risk_count: int
    created_action_count: int
    draft_count: int


class ImportExpiredError(ConflictError):
    default_message = "The import preview has expired; upload the file again"


class ImportNotConfirmableError(ConflictError):
    default_message = "The import batch cannot be confirmed"


class DuplicateImportNotAcceptedError(ConflictError):
    default_message = "The same file was already imported to this unit; accept the duplicate"


def _issue_record(issue: Issue) -> IssueRecord:
    return IssueRecord(
        severity=ImportIssueSeverity(issue.severity.value.lower()),
        sheet=issue.sheet,
        row=issue.row,
        column=issue.column,
        code=issue.code.value,
        message=issue.message,
    )


def _now() -> datetime:
    return datetime.now(UTC)


class ImportService:
    def __init__(self, contexts: TenantContextFactory, limits: ImportLimits) -> None:
        self._contexts = contexts
        self._limits = limits

    @property
    def max_upload_bytes(self) -> int:
        return self._limits.upload.max_bytes

    # ------------------------------------------------------------------ skabelon

    async def template(
        self, identity: EntraIdentity, selected_tenant_id: uuid.UUID, language: str
    ) -> bytes:
        """`downloadImportTemplate`: kun gyldig tenantkontekst kræves (alle medlemmer)."""
        async with self._contexts.open(identity, selected_tenant_id):
            pass
        return build_template(language)

    # ------------------------------------------------------------------ preview

    async def preview(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        unit_type: UnitType,
        unit_id: uuid.UUID,
        idempotency_key: str,
        filename: str,
        media_type: str | None,
        data: bytes,
        to_body: Callable[[PreviewRecord], JsonBody],
    ) -> MutationResponse:
        """IMP-001–IMP-005, IMP-010–IMP-012, IMP-014/015/017."""
        content_sha256 = hashlib.sha256(data).hexdigest()
        request = IdempotentRequest(
            key=idempotency_key,
            operation_id="previewRiskImport",
            path_params={"unitType": unit_type.value.upper(), "unitId": str(unit_id)},
            payload={"fileName": filename, "contentSha256": content_sha256},
        )
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            await load_visible_unit(tx, principal, unit_type, unit_id)
            require_unit_work(principal, unit_id)

            async def mutate() -> tuple[int, JsonBody]:
                check_upload(filename, media_type, data, self._limits.upload)
                parsed = parse_workbook(
                    data, max_risks=self._limits.max_risks, max_actions=self._limits.max_actions
                )
                issues: list[Issue] = list(parsed.issues)
                matches = await _catalog_matches(tx, unit_id, parsed.risks)
                for kind, kind_matches in matches.items():
                    issues.extend(catalog_issues(kind, kind_matches))
                issues.extend(
                    await _context_issues(tx, principal, unit_id, parsed.risks, parsed.actions)
                )
                repo = ImportRepository(tx)
                is_duplicate = await repo.completed_duplicate_exists(unit_id, content_sha256)
                if is_duplicate:
                    issues.append(
                        Issue(
                            Severity.WARNING,
                            IssueCode.DUPLICATE_FILE,
                            "The same file content was already imported to this unit; "
                            "confirming creates all risks and actions as new",
                        )
                    )
                errors, warnings = count_errors(issues)
                batch_id = await repo.create_batch(
                    NewBatch(
                        unit_id=unit_id,
                        filename=filename,
                        content_sha256=content_sha256,
                        risk_count=len(parsed.risks),
                        action_count=len(parsed.actions),
                        draft_count=sum(1 for r in parsed.risks if r.will_be_draft),
                        warning_count=warnings,
                        error_count=errors,
                    ),
                    principal.user_id,
                )
                await repo.add_staging_rows(
                    batch_id,
                    [(SHEET_TYPE_RISKS, r.row, r.reference, r.to_json()) for r in parsed.risks]
                    + [
                        (SHEET_TYPE_ACTIONS, a.row, a.reference, a.to_json())
                        for a in parsed.actions
                    ],
                )
                issue_records = [_issue_record(i) for i in issues]
                await repo.add_issues(batch_id, issue_records)
                batch = await repo.get_batch(batch_id)
                if batch is None:  # pragma: no cover – netop oprettet
                    raise NotFoundError()
                await _audit_batch(tx, principal, ACTION_IMPORT_PREVIEWED, batch)
                return 200, to_body(
                    _preview_record(batch, parsed.risks, issue_records, matches, is_duplicate)
                )

            return await run_idempotent(tx, request, principal.user_id, mutate)

    # ------------------------------------------------------------------ hent preview

    async def get(
        self, identity: EntraIdentity, selected_tenant_id: uuid.UUID, batch_id: uuid.UUID
    ) -> PreviewRecord:
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            repo = ImportRepository(tx)
            batch = await _load_batch(tx, principal, repo, batch_id)
            risks = await _staged_risks(repo, batch_id)
            matches = await _catalog_matches(tx, batch.unit_id, risks)
            is_duplicate = await repo.completed_duplicate_exists(
                batch.unit_id, batch.content_sha256, exclude=batch.id
            )
            return _preview_record(batch, risks, await repo.issues(batch_id), matches, is_duplicate)

    # ------------------------------------------------------------------ bekræft

    async def confirm(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        batch_id: uuid.UUID,
        request: IdempotentRequest,
        data: ConfirmInput,
        to_body: Callable[[ImportResultRecord], JsonBody],
    ) -> MutationResponse:
        """IMP-006–IMP-008, IMP-012/013, IMP-015–IMP-017: hele batchen i én transaktion."""
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            repo = ImportRepository(tx)
            await _load_batch(tx, principal, repo, batch_id)

            async def mutate() -> tuple[int, JsonBody]:
                batch = await repo.get_batch(batch_id, lock=True)
                if batch is None:  # pragma: no cover – netop læst
                    raise NotFoundError()
                if batch.status is not ImportStatus.VALIDATED or batch.error_count > 0:
                    raise ImportNotConfirmableError()
                if batch.expires_at <= _now():
                    raise ImportExpiredError()
                duplicate = await repo.completed_duplicate_exists(
                    batch.unit_id, batch.content_sha256, exclude=batch.id
                )
                if duplicate and not data.accept_duplicate:
                    raise DuplicateImportNotAcceptedError()
                staged = await repo.staging_rows(batch_id)
                risks = [
                    RiskRow.from_json(s.row_number, s.data)
                    for s in staged
                    if s.sheet_type == SHEET_TYPE_RISKS
                ]
                actions = [
                    ActionRow.from_json(s.row_number, s.data)
                    for s in staged
                    if s.sheet_type == SHEET_TYPE_ACTIONS
                ]
                catalog_ids = await _resolve_catalogs(tx, principal, batch, risks, data)
                result = await _create_all(tx, principal, batch, risks, actions, catalog_ids)
                await repo.mark_completed(
                    batch_id,
                    risk_count=result.created_risk_count,
                    action_count=result.created_action_count,
                    draft_count=result.draft_count,
                )
                completed = await repo.get_batch(batch_id)
                if completed is not None:
                    await _audit_batch(tx, principal, ACTION_IMPORT_COMPLETED, completed)
                return 200, to_body(result)

            return await run_idempotent(tx, request, principal.user_id, mutate)


# ---------------------------------------------------------------------------- hjælpere


async def _load_batch(
    tx: TenantSession, principal: Principal, repo: ImportRepository, batch_id: uuid.UUID
) -> BatchRecord:
    batch = await repo.get_batch(batch_id)
    if batch is None:
        raise NotFoundError()
    unit = await UnitRepository(tx).get(batch.unit_id)
    if unit is None:
        raise NotFoundError()
    await load_visible_unit(tx, principal, unit.unit_type, unit.id)
    require_unit_work(principal, unit.id)
    return batch


async def _staged_risks(repo: ImportRepository, batch_id: uuid.UUID) -> list[RiskRow]:
    return [
        RiskRow.from_json(s.row_number, s.data)
        for s in await repo.staging_rows(batch_id)
        if s.sheet_type == SHEET_TYPE_RISKS
    ]


async def _catalog_matches(
    tx: TenantSession, unit_id: uuid.UUID, risks: Sequence[RiskRow]
) -> dict[CatalogKind, dict[str, CatalogMatch]]:
    repo = ImportRepository(tx)
    result: dict[CatalogKind, dict[str, CatalogMatch]] = {}
    for kind, model in _CATALOG_MODELS.items():
        items = await repo.valid_catalog_items(model, unit_id)
        candidates = [CatalogCandidate(i.id, i.name, i.unit_id is not None) for i in items]
        values = [
            v
            for r in risks
            if (v := (r.objective if kind is CatalogKind.OBJECTIVE else r.category)) is not None
        ]
        result[kind] = match_catalog(values, candidates)
    return result


async def _context_issues(
    tx: TenantSession,
    principal: Principal,
    unit_id: uuid.UUID,
    risks: Sequence[RiskRow],
    actions: Sequence[ActionRow],
) -> list[Issue]:
    """F9-03a (medlemskab) og gældende matrix for aktiverbare risici (F6-13)."""
    issues: list[Issue] = []
    is_member = await RiskRepository(tx).active_member(unit_id, principal.user_id)
    if not is_member and actions:
        issues.append(
            Issue(
                Severity.ERROR,
                IssueCode.IMPORTER_NOT_UNIT_MEMBER,
                "You are responsible for imported actions and must be an active member of the unit",
                SHEET_ACTIONS,
            )
        )
    elif not is_member and risks:
        issues.append(
            Issue(
                Severity.WARNING,
                IssueCode.IMPORTER_NOT_UNIT_MEMBER,
                "You are not a member of the unit; risks are created without a risk owner",
            )
        )
    needs_matrix = any(not r.will_be_draft for r in risks)
    if needs_matrix and await AssessmentRepository(tx).effective_matrix_version_id(unit_id) is None:
        issues.append(
            Issue(
                Severity.ERROR,
                IssueCode.REQUIRED,
                "The unit has no published risk matrix; ratings cannot be saved",
            )
        )
    return issues


def _preview_record(
    batch: BatchRecord,
    risks: Sequence[RiskRow],
    issues: Sequence[IssueRecord],
    matches: Mapping[CatalogKind, Mapping[str, CatalogMatch]],
    is_duplicate: bool,
) -> PreviewRecord:
    def needing(kind: CatalogKind) -> list[str]:
        return [m.source_value for m in matches.get(kind, {}).values() if m.needs_resolution]

    can_confirm = (
        batch.status is ImportStatus.VALIDATED
        and batch.error_count == 0
        and batch.expires_at > _now()
    )
    return PreviewRecord(
        batch=batch,
        risks=risks,
        issues=issues,
        unknown_objectives=needing(CatalogKind.OBJECTIVE),
        unknown_categories=needing(CatalogKind.CATEGORY),
        is_duplicate=is_duplicate,
        can_confirm=can_confirm,
    )


async def _audit_batch(
    tx: TenantSession, principal: Principal, action: str, batch: BatchRecord
) -> None:
    """Kun metadata – ingen celleindhold (risikobeskrivelser logges ikke i batch-audit)."""
    correlation_id, request_id = correlation_reference()
    await append_audit_event(
        tx,
        actor_user_id=principal.user_id,
        action_type=action,
        object_type=OBJECT_IMPORT_BATCH,
        object_id=batch.id,
        before=None,
        after={
            "fileName": batch.filename,
            "contentSha256": batch.content_sha256,
            "status": batch.status.value.upper(),
            "riskCount": batch.risk_count,
            "actionCount": batch.action_count,
            "draftCount": batch.draft_count,
            "warningCount": batch.warning_count,
            "errorCount": batch.error_count,
        },
        correlation_id=correlation_id,
        request_id=request_id,
        unit_id=batch.unit_id,
    )


async def _audit(
    tx: TenantSession,
    principal: Principal,
    action: str,
    object_type: str,
    object_id: uuid.UUID,
    unit_id: uuid.UUID | None,
    *,
    before: dict[str, Any] | None,
    after: dict[str, Any],
) -> None:
    correlation_id, request_id = correlation_reference()
    await append_audit_event(
        tx,
        actor_user_id=principal.user_id,
        action_type=action,
        object_type=object_type,
        object_id=object_id,
        before=before,
        after=after,
        correlation_id=correlation_id,
        request_id=request_id,
        unit_id=unit_id,
    )


async def _resolve_catalogs(
    tx: TenantSession,
    principal: Principal,
    batch: BatchRecord,
    risks: Sequence[RiskRow],
    data: ConfirmInput,
) -> dict[CatalogKind, dict[str, uuid.UUID]]:
    """IMP-014–IMP-017: ét katalog-ID pr. normaliseret værdi; lokale poster oprettes (F9-10)."""
    matches = await _catalog_matches(tx, batch.unit_id, risks)
    imports = ImportRepository(tx)
    resolved: dict[CatalogKind, dict[str, uuid.UUID]] = {}
    issues: list[FieldIssue] = []
    plans: list[tuple[CatalogKind, CatalogMatch, CatalogResolutionInput | None]] = []
    for kind, inputs in (
        (CatalogKind.OBJECTIVE, data.objective_resolutions),
        (CatalogKind.CATEGORY, data.category_resolutions),
    ):
        path = _RESOLUTION_PATHS[kind]
        kind_matches = matches[kind]
        by_value: dict[str, CatalogResolutionInput] = {}
        for entry in inputs:
            key = normalize(entry.source_value)
            if key in by_value:
                issues.append(FieldIssue(path, f"Duplicate resolution for '{entry.source_value}'"))
            elif key not in kind_matches or not kind_matches[key].needs_resolution:
                issues.append(
                    FieldIssue(path, f"'{entry.source_value}' does not need a resolution")
                )
            else:
                by_value[key] = entry
        valid_ids = {c.id for c in await _all_candidates(imports, kind, batch.unit_id)}
        for key, match in kind_matches.items():
            chosen = by_value.get(key)
            if not match.needs_resolution:
                plans.append((kind, match, None))
                continue
            if chosen is None:
                issues.append(FieldIssue(path, f"Choose how to resolve '{match.source_value}'"))
            elif chosen.resolution == "MAP_EXISTING":
                if chosen.target_id is None or chosen.target_id not in valid_ids:
                    issues.append(
                        FieldIssue(
                            path,
                            f"'{match.source_value}' must map to an active catalog value "
                            "valid for the unit",
                        )
                    )
                else:
                    plans.append((kind, match, chosen))
            elif chosen.resolution == "CREATE_LOCAL":
                if match.is_ambiguous or chosen.target_id is not None:
                    issues.append(
                        FieldIssue(
                            path, f"'{match.source_value}' must be mapped to an existing value"
                        )
                    )
                elif await CatalogRepository(tx, _CATALOG_MODELS[kind]).name_taken(
                    batch.unit_id, match.source_value
                ):
                    issues.append(
                        FieldIssue(
                            path,
                            f"An inactive local value named '{match.source_value}' exists; "
                            "map to an active value instead",
                        )
                    )
                else:
                    plans.append((kind, match, chosen))
            else:
                issues.append(FieldIssue(path, "Unknown resolution"))
    if issues:
        raise RequestValidationFailedError.many(issues)

    for kind, match, item in plans:
        catalog_type = _CATALOG_TYPES[kind]
        key = normalize(match.source_value)
        if item is None:
            target = match.candidates[0].id
            await imports.add_resolution(
                batch.id,
                catalog_type,
                match.source_value,
                ImportCatalogDecision.MATCHED,
                matched_id=target,
                created_local_id=None,
                resolved_by=principal.user_id,
            )
        elif item.resolution == "MAP_EXISTING":
            assert item.target_id is not None  # noqa: S101 – valideret ovenfor
            target = item.target_id
            await imports.add_resolution(
                batch.id,
                catalog_type,
                match.source_value,
                ImportCatalogDecision.MATCHED,
                matched_id=target,
                created_local_id=None,
                resolved_by=principal.user_id,
            )
        else:
            target = await _create_local_item(
                tx, principal, kind, batch.unit_id, match.source_value
            )
            await imports.add_resolution(
                batch.id,
                catalog_type,
                match.source_value,
                ImportCatalogDecision.CREATE_LOCAL,
                matched_id=None,
                created_local_id=target,
                resolved_by=principal.user_id,
            )
        resolved.setdefault(kind, {})[key] = target
    return resolved


async def _all_candidates(
    repo: ImportRepository, kind: CatalogKind, unit_id: uuid.UUID
) -> list[CatalogCandidate]:
    items = await repo.valid_catalog_items(_CATALOG_MODELS[kind], unit_id)
    return [CatalogCandidate(i.id, i.name, i.unit_id is not None) for i in items]


async def _create_local_item(
    tx: TenantSession, principal: Principal, kind: CatalogKind, unit_id: uuid.UUID, name: str
) -> uuid.UUID:
    """IMP-015/016: lokal post for den valgte enhed; tenantkataloget ændres aldrig."""
    model = _CATALOG_MODELS[kind]
    repo = CatalogRepository(tx, model)
    item_id = await repo.create(
        NewCatalogItem(name=name, description=None, unit_id=unit_id), principal.user_id
    )
    record = await repo.get(item_id)
    if record is None:  # pragma: no cover
        raise NotFoundError()
    service_kind = (
        CatalogServiceKind.OBJECTIVE
        if kind is CatalogKind.OBJECTIVE
        else CatalogServiceKind.CATEGORY
    )
    await _audit(
        tx,
        principal,
        (
            ACTION_RISK_OBJECTIVE_CREATED
            if kind is CatalogKind.OBJECTIVE
            else ACTION_RISK_CATEGORY_CREATED
        ),
        OBJECT_RISK_OBJECTIVE if kind is CatalogKind.OBJECTIVE else OBJECT_RISK_CATEGORY,
        item_id,
        unit_id,
        before=None,
        after=catalog_snapshot(record, service_kind),
    )
    return item_id


async def _create_all(
    tx: TenantSession,
    principal: Principal,
    batch: BatchRecord,
    risks: Sequence[RiskRow],
    actions: Sequence[ActionRow],
    catalog_ids: Mapping[CatalogKind, Mapping[str, uuid.UUID]],
) -> ImportResultRecord:
    """Opretter alt i staging-rækkefølge. Fejl ruller hele transaktionen tilbage (IMP-008)."""
    unit_id = batch.unit_id
    risk_repo = RiskRepository(tx)
    action_repo = ActionRepository(tx)
    assessment_repo = AssessmentRepository(tx)
    # F9-03/F9-03a: den, der importerer, er ansvarlig – som risikoejer kun ved medlemskab.
    owner_user_id = (
        principal.user_id if await risk_repo.active_member(unit_id, principal.user_id) else None
    )
    matrix_version_id: uuid.UUID | None = None
    if any(not r.will_be_draft for r in risks):
        matrix_version_id = await assessment_repo.effective_matrix_version_id(unit_id)
        if matrix_version_id is None:
            raise NoEffectiveMatrixError()
    now = _now()
    created_actions = drafts = 0

    def catalog_id(kind: CatalogKind, value: str | None) -> uuid.UUID | None:
        return None if value is None else catalog_ids[kind][normalize(value)]

    for row in risks:
        risk_id = await risk_repo.create(
            NewRisk(
                owner_unit_id=unit_id,
                title=row.title,
                risk_event=row.risk_event,
                cause=row.cause,
                consequence=row.consequence,
                risk_objective_id=catalog_id(CatalogKind.OBJECTIVE, row.objective),
                risk_category_id=catalog_id(CatalogKind.CATEGORY, row.category),
                owner_user_id=owner_user_id,
                next_review_date=row.next_review_date,
            ),
            principal.user_id,
        )
        risk = await _reload(risk_repo, risk_id)
        await _audit(
            tx,
            principal,
            ACTION_RISK_CREATED,
            OBJECT_RISK,
            risk_id,
            unit_id,
            before=None,
            after=risk_snapshot(risk),
        )
        target_ids: list[uuid.UUID] = []
        target_rows = {id(a) for a in target_actions(row, actions)}
        for action in actions_for(row, actions):
            status = ActionStatus(action.status)
            action_id = await action_repo.create(
                NewAction(
                    risk_id=risk_id,
                    scope=ActionScope.COMMON,
                    unit_id=None,
                    description=action.description,
                    responsible_user_id=principal.user_id,
                    deadline=action.deadline,
                    status=DbActionStatus(action.status.lower()),
                    expected_effect=action.expected_effect,
                    completed_at=completed_at_for(status, None, None, now),
                ),
                principal.user_id,
            )
            created_actions += 1
            if id(action) in target_rows:
                target_ids.append(action_id)
            record = await action_repo.get(action_id)
            if record is not None:
                await _audit(
                    tx,
                    principal,
                    ACTION_MITIGATING_ACTION_CREATED,
                    OBJECT_MITIGATING_ACTION,
                    action_id,
                    unit_id,
                    before=None,
                    after=action_snapshot(record),
                )
        if row.will_be_draft:
            drafts += 1
            continue
        assert matrix_version_id is not None  # noqa: S101 – sat ovenfor
        assert row.inherent is not None and row.residual is not None  # noqa: S101
        values = {
            AssessmentType.INHERENT: RatingInput(
                row.inherent.probability, row.inherent.impact, IMPORT_RATIONALE
            ),
            AssessmentType.RESIDUAL: RatingInput(
                row.residual.probability, row.residual.impact, IMPORT_RATIONALE
            ),
        }
        if row.target is not None:
            values[AssessmentType.TARGET] = RatingInput(
                row.target.probability, row.target.impact, IMPORT_RATIONALE
            )
        assessment_id = await assessment_repo.create(
            risk_id=risk_id,
            unit_id=unit_id,
            matrix_version_id=matrix_version_id,
            actor_user_id=principal.user_id,
            values=values,
            target_action_ids=target_ids if row.target is not None else [],
        )
        assessment = await assessment_repo.get(assessment_id)
        if assessment is not None:
            await _audit(
                tx,
                principal,
                ACTION_RISK_ASSESSMENT_SAVED,
                OBJECT_RISK_ASSESSMENT,
                assessment_id,
                unit_id,
                before=None,
                after=assessment_snapshot(assessment),
            )
        risk = await _transition(
            tx, principal, risk_repo, risk_id, RiskStatus.OPEN, ACTION_RISK_ACTIVATED
        )
        if row.final_status in {"MITIGATING", "ACCEPTED"}:
            await risk_repo.set_status_reason(None)
            await _transition(
                tx,
                principal,
                risk_repo,
                risk_id,
                RiskStatus(row.final_status.lower()),
                ACTION_RISK_STATUS_CHANGED,
            )
    return ImportResultRecord(
        batch_id=batch.id,
        created_risk_count=len(risks),
        created_action_count=created_actions,
        draft_count=drafts,
    )


async def _reload(repo: RiskRepository, risk_id: uuid.UUID) -> Any:
    risk = await repo.get(risk_id, with_links=True)
    if risk is None:  # pragma: no cover – netop oprettet
        raise NotFoundError()
    return risk


async def _transition(
    tx: TenantSession,
    principal: Principal,
    repo: RiskRepository,
    risk_id: uuid.UUID,
    status: RiskStatus,
    action: str,
) -> Any:
    """Statusskift via CAS, så DB-triggere (aktiveringstjek, historik) kører som ved API'et."""
    before = await _reload(repo, risk_id)
    result = await repo.update_if_version(
        risk_id, before.version, {"status": status, "updated_by": principal.user_id}
    )
    if result.outcome is not CasOutcome.UPDATED:  # pragma: no cover – låst i samme transaktion
        raise ConflictError()
    after = await _reload(repo, risk_id)
    await _audit(
        tx,
        principal,
        action,
        OBJECT_RISK,
        risk_id,
        after.owner_unit.id,
        before=risk_snapshot(before),
        after=risk_snapshot(after),
    )
    return after
