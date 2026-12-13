"""Vurderinger og vurderingskladder (04 tag Assessments).

`listRiskAssessments`, `saveRiskAssessment`, `getCurrentRiskAssessment`, `getAssessmentDraft`,
`upsertAssessmentDraft` og `deleteAssessmentDraft` samt tilknyttede enheders egne vurderinger
(`getLinkedUnitAssessment`/`saveLinkedUnitAssessment`, Fase 7; LNK-004, LNK-010).
"""

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Path, Query
from fastapi.responses import JSONResponse

from app.api.auth import IdentityDep
from app.api.dependencies import AssessmentServiceDep
from app.api.headers import parse_if_match, parse_if_match_or_star
from app.api.v1.common import (
    DEFAULT_PAGE_LIMIT,
    CursorQuery,
    IdempotencyKeyHeader,
    IfMatchHeader,
    LimitQuery,
    TenantHeader,
    idempotent_request,
    mutation_response,
)
from app.api.v1.risks import rating_out, unit_ref_out, user_out
from app.api.v1.schemas import (
    AssessmentCreateIn,
    AssessmentDraftOut,
    AssessmentDraftUpsertIn,
    AssessmentListOut,
    AssessmentOut,
    LinkedUnitAssessmentOut,
    OperationResultOut,
    PageMetaOut,
    PartialRatingIO,
    RatingIn,
    RatingOut,
)
from app.api.v1.units import DB_UNIT_TYPE
from app.application.assessments import DraftInput, NewAssessment
from app.infrastructure.db.enums import AssessmentType
from app.infrastructure.db.repositories.assessments import (
    AssessmentRecord,
    DraftRecord,
    PartialRating,
    RatingInput,
)
from app.infrastructure.db.repositories.units import UnitRecord, UnitRefRecord

router = APIRouter(tags=["Assessments"])

RiskIdPath = Annotated[uuid.UUID, Path(alias="riskId")]
UnitTypePath = Annotated[Literal["PROGRAM", "PROJECT"], Path(alias="unitType")]
UnitIdPath = Annotated[uuid.UUID, Path(alias="unitId")]
UnitIdQuery = Annotated[uuid.UUID, Query(alias="unitId")]
OptionalUnitIdQuery = Annotated[uuid.UUID | None, Query(alias="assessmentUnitId")]
AssessmentUnitIdQuery = Annotated[uuid.UUID, Query(alias="assessmentUnitId")]
AssessmentUnitTypeQuery = Annotated[
    Literal["PROGRAM", "PROJECT"], Query(alias="assessmentUnitType")
]


def _required_rating(record: AssessmentRecord, kind: AssessmentType) -> RatingOut:
    rating = rating_out(record.values.get(kind))
    if rating is None:  # pragma: no cover – DB kræver Inherent og Residual (completeness)
        raise RuntimeError("Saved assessment is missing a mandatory value")
    return rating


def to_assessment_out(record: AssessmentRecord) -> AssessmentOut:
    return AssessmentOut(
        id=record.id,
        risk_id=record.risk_id,
        assessment_unit=unit_ref_out(record.unit),
        version_number=record.version_no,
        inherent=_required_rating(record, AssessmentType.INHERENT),
        residual=_required_rating(record, AssessmentType.RESIDUAL),
        target=rating_out(record.values.get(AssessmentType.TARGET)),
        target_action_ids=list(record.target_action_ids),
        matrix_version_id=record.matrix_version_id,
        saved_at=record.assessed_at,
        saved_by=user_out(record.assessed_by),
    )


def _assessment_body(record: AssessmentRecord) -> dict[str, Any]:
    return to_assessment_out(record).model_dump(mode="json", by_alias=True)


def to_linked_out(unit: UnitRecord, record: AssessmentRecord | None) -> LinkedUnitAssessmentOut:
    """LNK-010: `NOT_ASSESSED` indtil enheden selv har gemt; ejerens vurdering kopieres ikke."""
    ref = UnitRefRecord(id=unit.id, unit_type=unit.unit_type, code=unit.code, name=unit.name)
    return LinkedUnitAssessmentOut(
        status="ASSESSED" if record is not None else "NOT_ASSESSED",
        unit=unit_ref_out(ref),
        assessment=to_assessment_out(record) if record is not None else None,
    )


def _new_assessment(body: AssessmentCreateIn) -> NewAssessment:
    return NewAssessment(
        unit_type=DB_UNIT_TYPE[body.assessment_unit_type],
        unit_id=body.assessment_unit_id,
        inherent=_rating_input(body.inherent),
        residual=_rating_input(body.residual),
        target=_rating_input(body.target) if body.target is not None else None,
        target_action_ids=body.target_action_ids,
    )


def _rating_input(rating: RatingIn) -> RatingInput:
    return RatingInput(
        probability=rating.probability, impact=rating.impact, rationale=rating.rationale
    )


def _partial(rating: PartialRatingIO | None) -> PartialRating | None:
    if rating is None:
        return None
    fields = rating.model_fields_set
    return PartialRating(
        probability=rating.probability if "probability" in fields else None,
        impact=rating.impact if "impact" in fields else None,
        rationale=rating.rationale if "rationale" in fields else None,
    )


def _partial_out(rating: PartialRating | None) -> PartialRatingIO | None:
    if rating is None:
        return None
    present: dict[str, Any] = {
        k: v
        for k, v in (
            ("probability", rating.probability),
            ("impact", rating.impact),
            ("rationale", rating.rationale),
        )
        if v is not None
    }
    return PartialRatingIO.model_validate(present)


def _draft_response(draft: DraftRecord) -> JSONResponse:
    out = AssessmentDraftOut(
        id=draft.id,
        risk_id=draft.risk_id,
        unit_id=draft.unit_id,
        matrix_version_id=draft.matrix_version_id,
        version=draft.version,
        inherent=_partial_out(draft.inherent),
        residual=_partial_out(draft.residual),
        target=_partial_out(draft.target),
        updated_at=draft.updated_at,
        updated_by=user_out(draft.updated_by),
    )
    # 04 AssessmentDraft/PartialRatingInput: `additionalProperties: false`, felter ikke nullable
    # → fraværende værdier udelades (ikke null).
    return JSONResponse(out.model_dump(mode="json", by_alias=True, exclude_none=True))


# --------------------------------------------------------------------------- gemte vurderinger


@router.get(
    "/risks/{riskId}/assessments",
    operation_id="listRiskAssessments",
    response_model=AssessmentListOut,
)
async def list_risk_assessments(
    risk_id: RiskIdPath,
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: AssessmentServiceDep,
    limit: LimitQuery = DEFAULT_PAGE_LIMIT,
    cursor: CursorQuery = None,
    assessment_unit_id: OptionalUnitIdQuery = None,
) -> AssessmentListOut:
    page = await service.list(identity, x_tenant_id, risk_id, assessment_unit_id, limit, cursor)
    return AssessmentListOut(
        items=[to_assessment_out(r) for r in page.items],
        meta=PageMetaOut(limit=page.limit, next_cursor=page.next_cursor, has_more=page.has_more),
    )


@router.post(
    "/risks/{riskId}/assessments",
    operation_id="saveRiskAssessment",
    status_code=201,
    response_model=AssessmentOut,
    response_class=JSONResponse,
)
async def save_risk_assessment(
    risk_id: RiskIdPath,
    x_tenant_id: TenantHeader,
    idempotency_key: IdempotencyKeyHeader,
    body: AssessmentCreateIn,
    identity: IdentityDep,
    service: AssessmentServiceDep,
) -> JSONResponse:
    result = await service.save(
        identity,
        x_tenant_id,
        risk_id,
        idempotent_request(idempotency_key, "saveRiskAssessment", {"riskId": str(risk_id)}, body),
        _new_assessment(body),
        _assessment_body,
    )
    return mutation_response(result)


@router.get(
    "/risks/{riskId}/assessments/current",
    operation_id="getCurrentRiskAssessment",
    response_model=AssessmentOut,
)
async def get_current_risk_assessment(
    risk_id: RiskIdPath,
    x_tenant_id: TenantHeader,
    assessment_unit_type: AssessmentUnitTypeQuery,
    assessment_unit_id: AssessmentUnitIdQuery,
    identity: IdentityDep,
    service: AssessmentServiceDep,
) -> AssessmentOut:
    record = await service.current(
        identity, x_tenant_id, risk_id, DB_UNIT_TYPE[assessment_unit_type], assessment_unit_id
    )
    return to_assessment_out(record)


# --------------------------------------------------------------------------- kladder


@router.get(
    "/risks/{riskId}/assessment-drafts",
    operation_id="getAssessmentDraft",
    response_model=AssessmentDraftOut,
    response_class=JSONResponse,
)
async def get_assessment_draft(
    risk_id: RiskIdPath,
    x_tenant_id: TenantHeader,
    unit_id: UnitIdQuery,
    identity: IdentityDep,
    service: AssessmentServiceDep,
) -> JSONResponse:
    return _draft_response(await service.get_draft(identity, x_tenant_id, risk_id, unit_id))


@router.put(
    "/risks/{riskId}/assessment-drafts",
    operation_id="upsertAssessmentDraft",
    response_model=AssessmentDraftOut,
    response_class=JSONResponse,
)
async def upsert_assessment_draft(
    risk_id: RiskIdPath,
    x_tenant_id: TenantHeader,
    if_match: IfMatchHeader,
    body: AssessmentDraftUpsertIn,
    identity: IdentityDep,
    service: AssessmentServiceDep,
) -> JSONResponse:
    draft = await service.upsert_draft(
        identity,
        x_tenant_id,
        risk_id,
        parse_if_match_or_star(if_match),
        DraftInput(
            unit_id=body.unit_id,
            matrix_version_id=body.matrix_version_id,
            inherent=_partial(body.inherent),
            residual=_partial(body.residual),
            target=_partial(body.target),
        ),
    )
    return _draft_response(draft)


@router.delete(
    "/risks/{riskId}/assessment-drafts",
    operation_id="deleteAssessmentDraft",
    response_model=OperationResultOut,
)
async def delete_assessment_draft(
    risk_id: RiskIdPath,
    x_tenant_id: TenantHeader,
    unit_id: UnitIdQuery,
    if_match: IfMatchHeader,
    identity: IdentityDep,
    service: AssessmentServiceDep,
) -> OperationResultOut:
    await service.delete_draft(identity, x_tenant_id, risk_id, unit_id, parse_if_match(if_match))
    return OperationResultOut(success=True)


# --------------------------------------------------------------------------- tilknyttet enhed


@router.get(
    "/units/{unitType}/{unitId}/linked-risks/{riskId}/assessment",
    operation_id="getLinkedUnitAssessment",
    response_model=LinkedUnitAssessmentOut,
)
async def get_linked_unit_assessment(
    unit_type: UnitTypePath,
    unit_id: UnitIdPath,
    risk_id: RiskIdPath,
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: AssessmentServiceDep,
) -> LinkedUnitAssessmentOut:
    unit, record = await service.get_linked(
        identity, x_tenant_id, DB_UNIT_TYPE[unit_type], unit_id, risk_id
    )
    return to_linked_out(unit, record)


@router.post(
    "/units/{unitType}/{unitId}/linked-risks/{riskId}/assessment",
    operation_id="saveLinkedUnitAssessment",
    status_code=201,
    response_model=LinkedUnitAssessmentOut,
    response_class=JSONResponse,
)
async def save_linked_unit_assessment(
    unit_type: UnitTypePath,
    unit_id: UnitIdPath,
    risk_id: RiskIdPath,
    x_tenant_id: TenantHeader,
    idempotency_key: IdempotencyKeyHeader,
    body: AssessmentCreateIn,
    identity: IdentityDep,
    service: AssessmentServiceDep,
) -> JSONResponse:
    path = {"unitType": unit_type, "unitId": str(unit_id), "riskId": str(risk_id)}
    result = await service.save_linked(
        identity,
        x_tenant_id,
        DB_UNIT_TYPE[unit_type],
        unit_id,
        risk_id,
        idempotent_request(idempotency_key, "saveLinkedUnitAssessment", path, body),
        _new_assessment(body),
        lambda record: to_linked_out_record(record).model_dump(mode="json", by_alias=True),
    )
    return mutation_response(result)


def to_linked_out_record(record: AssessmentRecord) -> LinkedUnitAssessmentOut:
    return LinkedUnitAssessmentOut(
        status="ASSESSED", unit=unit_ref_out(record.unit), assessment=to_assessment_out(record)
    )
