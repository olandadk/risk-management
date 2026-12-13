"""Vurderinger og vurderingskladder (06 §6 Fase 6; ASM-001–ASM-011, MAT-005, MAT-021/023).

En gemt vurdering er en ny, uforanderlig version med score, zonesnapshot og den matrixversion,
der var gældende ved gemning (ASM-003). Matrixversionen vælges af serveren. Kladder er
arbejdskopier uden historik og uden audit (F6-12). Adgang: CR-2026-12-12-fase6-risks F6-02.
"""

import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime

from app.application.audit import (
    ACTION_RISK_ASSESSMENT_SAVED,
    OBJECT_RISK_ASSESSMENT,
    correlation_reference,
)
from app.application.idempotency import (
    IdempotentRequest,
    JsonBody,
    MutationResponse,
    run_idempotent,
)
from app.application.pagination import Page, decode_cursor, make_page
from app.application.risks import load_readable_risk
from app.application.tenant_context import TenantContextFactory
from app.domain.errors import (
    DomainError,
    FieldIssue,
    NotFoundError,
    PreconditionFailedError,
    RequestValidationFailedError,
)
from app.domain.identity import EntraIdentity
from app.domain.policy import Principal, can_see_unit, require_unit_work
from app.domain.risks import (
    NoEffectiveMatrixError,
    RiskDeletedError,
    is_blank,
    raise_if_issues,
    target_issues,
)
from app.infrastructure.db.enums import AssessmentType, UnitType
from app.infrastructure.db.repositories.assessments import (
    AssessmentRecord,
    AssessmentRepository,
    DraftRecord,
    PartialRating,
    RatingInput,
)
from app.infrastructure.db.repositories.audit import append_audit_event
from app.infrastructure.db.repositories.risks import RiskRecord
from app.infrastructure.db.repositories.units import UnitRecord, UnitRepository
from app.infrastructure.db.repository import CasOutcome
from app.infrastructure.db.tenant_session import TenantSession


@dataclass(frozen=True, slots=True)
class NewAssessment:
    unit_type: UnitType
    unit_id: uuid.UUID
    inherent: RatingInput
    residual: RatingInput
    target: RatingInput | None
    target_action_ids: Sequence[uuid.UUID]


@dataclass(frozen=True, slots=True)
class DraftInput:
    unit_id: uuid.UUID
    matrix_version_id: uuid.UUID
    inherent: PartialRating | None
    residual: PartialRating | None
    target: PartialRating | None


async def _assessment_unit(
    tx: TenantSession,
    principal: Principal,
    risk: RiskRecord,
    unit_id: uuid.UUID,
    unit_type: UnitType | None = None,
) -> UnitRecord:
    """F6-02: vurderingsenheden ejer eller er tilknyttet risikoen og er synlig (ellers 404)."""
    related = unit_id == risk.owner_unit.id or any(
        link.unit.id == unit_id for link in risk.linked_units
    )
    unit = await UnitRepository(tx).get(unit_id) if related else None
    if (
        unit is None
        or (unit_type is not None and unit.unit_type != unit_type)
        or not can_see_unit(principal, unit.id, unit_is_active=unit.is_active)
    ):
        raise NotFoundError()
    return unit


def _rationale_issues(ratings: dict[str, RatingInput | None]) -> list[FieldIssue]:
    """02 `btrim(rationale) <> ''`: begrundelse er obligatorisk for hver gemt type (05 §7.9)."""
    return [
        FieldIssue(f"body.{kind}.rationale", "Rationale must not be blank")
        for kind, rating in ratings.items()
        if rating is not None and is_blank(rating.rationale)
    ]


def _assessment_snapshot(record: AssessmentRecord) -> dict[str, object]:
    return {
        "riskId": str(record.risk_id),
        "assessmentUnitId": str(record.unit.id),
        "versionNumber": record.version_no,
        "matrixVersionId": str(record.matrix_version_id),
        "values": {
            kind.value.upper(): {
                "probability": rating.probability,
                "impact": rating.impact,
                "score": rating.score,
                "zone": rating.saved_zone.value.upper(),
            }
            for kind, rating in record.values.items()
        },
        "targetActionIds": [str(a) for a in record.target_action_ids],
    }


class AssessmentService:
    def __init__(self, contexts: TenantContextFactory) -> None:
        self._contexts = contexts

    # ------------------------------------------------------------------ gemte vurderinger

    async def list(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        risk_id: uuid.UUID,
        unit_id: uuid.UUID | None,
        limit: int,
        cursor: str | None,
    ) -> Page[AssessmentRecord]:
        after = _decode_history_cursor(cursor)
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            await load_readable_risk(tx, principal, risk_id)
            rows = await AssessmentRepository(tx).history(risk_id, unit_id, limit, after)
        return make_page(rows, limit, lambda r: (r.assessed_at.isoformat(), r.id))

    async def current(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        risk_id: uuid.UUID,
        unit_type: UnitType,
        unit_id: uuid.UUID,
    ) -> AssessmentRecord:
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            risk = await load_readable_risk(tx, principal, risk_id, with_links=True)
            await _assessment_unit(tx, principal, risk, unit_id, unit_type)
            record = await AssessmentRepository(tx).current(risk_id, unit_id)
            if record is None:
                raise NotFoundError()
            return record

    async def save(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        risk_id: uuid.UUID,
        request: IdempotentRequest,
        data: NewAssessment,
        to_body: Callable[[AssessmentRecord], JsonBody],
    ) -> MutationResponse:
        """ASM-002–ASM-006: ny version; gældende med det samme. Ingen automatik (ASM-008/009)."""
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            risk = await load_readable_risk(tx, principal, risk_id, with_links=True)
            unit = await _assessment_unit(tx, principal, risk, data.unit_id, data.unit_type)
            require_unit_work(principal, unit.id)
            return await self._save(
                tx, principal, risk, unit, request, data, to_body, RiskDeletedError
            )

    # ------------------------------------------------------------------ tilknyttet enhed (Fase 7)

    async def _linked_context(
        self,
        tx: TenantSession,
        principal: Principal,
        unit_type: UnitType,
        unit_id: uuid.UUID,
        risk_id: uuid.UUID,
    ) -> tuple[RiskRecord, UnitRecord]:
        """F7-08: enheden skal være tilknyttet risikoen (ikke ejer) og synlig – ellers 404."""
        risk = await load_readable_risk(tx, principal, risk_id, with_links=True)
        if not any(link.unit.id == unit_id for link in risk.linked_units):
            raise NotFoundError()
        return risk, await _assessment_unit(tx, principal, risk, unit_id, unit_type)

    async def get_linked(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        unit_type: UnitType,
        unit_id: uuid.UUID,
        risk_id: uuid.UUID,
    ) -> tuple[UnitRecord, AssessmentRecord | None]:
        """LNK-010: enhedens egen seneste vurdering eller `None` (Not Assessed).

        Ejerens vurdering kopieres aldrig til den tilknyttede enhed.
        """
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            _risk, unit = await self._linked_context(tx, principal, unit_type, unit_id, risk_id)
            return unit, await AssessmentRepository(tx).current(risk_id, unit.id)

    async def save_linked(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        unit_type: UnitType,
        unit_id: uuid.UUID,
        risk_id: uuid.UUID,
        request: IdempotentRequest,
        data: NewAssessment,
        to_body: Callable[[AssessmentRecord], JsonBody],
    ) -> MutationResponse:
        """LNK-004/IAM-008: tilknyttet enheds egen, manuelt gemte vurderingsversion (F7-08)."""
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            risk, unit = await self._linked_context(tx, principal, unit_type, unit_id, risk_id)
            require_unit_work(principal, unit.id)
            mismatched = [
                FieldIssue(path, "Must match the unit in the path")
                for path, ok in (
                    ("body.assessmentUnitType", data.unit_type == unit.unit_type),
                    ("body.assessmentUnitId", data.unit_id == unit.id),
                )
                if not ok
            ]
            raise_if_issues(mismatched)
            # Operationen deklarerer ikke 409: slettet risiko → 404 (F7-08, som F6-05).
            return await self._save(
                tx, principal, risk, unit, request, data, to_body, NotFoundError
            )

    async def _save(
        self,
        tx: TenantSession,
        principal: Principal,
        risk: RiskRecord,
        unit: UnitRecord,
        request: IdempotentRequest,
        data: NewAssessment,
        to_body: Callable[[AssessmentRecord], JsonBody],
        deleted_error: type[DomainError],
    ) -> MutationResponse:
        """Fælles gemmelogik for ejer- og tilknyttet kontekst (F6-13, F7-08)."""
        risk_id = risk.id

        async def mutate() -> tuple[int, JsonBody]:
            if risk.is_deleted:
                raise deleted_error()
            raise_if_issues(
                [
                    *_rationale_issues(
                        {
                            "inherent": data.inherent,
                            "residual": data.residual,
                            "target": data.target,
                        }
                    ),
                    *target_issues(data.target is not None, data.target_action_ids),
                ]
            )
            repo = AssessmentRepository(tx)
            action_ids = list(dict.fromkeys(data.target_action_ids))
            if action_ids and await repo.action_ids_for_risk(risk_id, action_ids) != set(
                action_ids
            ):
                raise RequestValidationFailedError(
                    "body.targetActionIds", "Actions must belong to the same risk"
                )
            matrix_version_id = await repo.effective_matrix_version_id(unit.id)
            if matrix_version_id is None:
                raise NoEffectiveMatrixError()
            values = {
                AssessmentType.INHERENT: data.inherent,
                AssessmentType.RESIDUAL: data.residual,
            }
            if data.target is not None:
                values[AssessmentType.TARGET] = data.target
            assessment_id = await repo.create(
                risk_id=risk_id,
                unit_id=unit.id,
                matrix_version_id=matrix_version_id,
                actor_user_id=principal.user_id,
                values=values,
                target_action_ids=action_ids,
            )
            record = await repo.get(assessment_id)
            if record is None:  # pragma: no cover
                raise NotFoundError()
            correlation_id, request_id = correlation_reference()
            await append_audit_event(
                tx,
                actor_user_id=principal.user_id,
                action_type=ACTION_RISK_ASSESSMENT_SAVED,
                object_type=OBJECT_RISK_ASSESSMENT,
                object_id=record.id,
                before=None,
                after=_assessment_snapshot(record),
                correlation_id=correlation_id,
                request_id=request_id,
                unit_id=unit.id,
            )
            return 201, to_body(record)

        return await run_idempotent(tx, request, principal.user_id, mutate)

    # ------------------------------------------------------------------ kladder

    async def _draft_context(
        self, tx: TenantSession, principal: Principal, risk_id: uuid.UUID, unit_id: uuid.UUID
    ) -> UnitRecord:
        risk = await load_readable_risk(tx, principal, risk_id, with_links=True)
        if risk.is_deleted:
            # F6-05: kladde-operationerne deklarerer ikke 409.
            raise NotFoundError()
        return await _assessment_unit(tx, principal, risk, unit_id)

    async def get_draft(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        risk_id: uuid.UUID,
        unit_id: uuid.UUID,
    ) -> DraftRecord:
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            await self._draft_context(tx, principal, risk_id, unit_id)
            draft = await AssessmentRepository(tx).get_draft(risk_id, unit_id)
            if draft is None:
                raise NotFoundError()
            return draft

    async def upsert_draft(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        risk_id: uuid.UUID,
        expected_version: int | None,
        data: DraftInput,
    ) -> DraftRecord:
        """ASM-001: gem kladde uden historik. `expected_version=None` = `If-Match: *` (F6-12)."""
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            unit = await self._draft_context(tx, principal, risk_id, data.unit_id)
            require_unit_work(principal, unit.id)
            repo = AssessmentRepository(tx)
            if data.target is not None and (
                data.target.probability is None or data.target.impact is None
            ):
                raise RequestValidationFailedError(
                    "body.target", "A Target draft requires both probability and impact"
                )
            if data.matrix_version_id != await repo.effective_matrix_version_id(unit.id):
                raise RequestValidationFailedError(
                    "body.matrixVersionId", "matrixVersionId must be the unit's effective matrix"
                )
            values = repo.draft_values(
                data.matrix_version_id,
                {"inherent": data.inherent, "residual": data.residual, "target": data.target},
                principal.user_id,
            )
            existing = await repo.get_draft(risk_id, unit.id)
            if existing is None:
                if expected_version is not None:
                    raise PreconditionFailedError()
                await repo.insert_draft(risk_id, unit.id, values)
            else:
                if expected_version is None or expected_version != existing.version:
                    raise PreconditionFailedError()
                result = await repo.update_draft(existing.id, expected_version, values)
                if result.outcome is not CasOutcome.UPDATED:
                    raise PreconditionFailedError()
            saved = await repo.get_draft(risk_id, unit.id)
            if saved is None:  # pragma: no cover
                raise NotFoundError()
            return saved

    async def delete_draft(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        risk_id: uuid.UUID,
        unit_id: uuid.UUID,
        expected_version: int,
    ) -> None:
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            unit = await self._draft_context(tx, principal, risk_id, unit_id)
            require_unit_work(principal, unit.id)
            repo = AssessmentRepository(tx)
            existing = await repo.get_draft(risk_id, unit.id)
            if existing is None:
                raise NotFoundError()
            if existing.version != expected_version or not await repo.delete_draft(
                existing.id, expected_version
            ):
                raise PreconditionFailedError()


def _decode_history_cursor(cursor: str | None) -> tuple[datetime, uuid.UUID] | None:
    values = decode_cursor(cursor, 2)
    if values is None:
        return None
    try:
        return datetime.fromisoformat(values[0]), uuid.UUID(values[1])
    except ValueError:
        raise RequestValidationFailedError("query.cursor", "Invalid cursor") from None
