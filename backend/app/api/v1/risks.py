"""Risici (04 tag Risks): register, papirkurv, kladde, detalje, opdatering og livscyklus.

Tynde routere: ingen ORM-adgang (CLAUDE.md §3). Fase 7: `listLinkedRisks` og
`transferRiskOwnership` er her; tilknytningerne (`*RiskUnitLink*`) ligger i `risk_links.py`.
"""

import uuid
from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Path, Query, Response
from fastapi.responses import JSONResponse

from app.api.auth import IdentityDep
from app.api.dependencies import RiskServiceDep
from app.api.headers import parse_if_match
from app.api.v1.catalogs import to_category_out, to_objective_out
from app.api.v1.common import (
    DEFAULT_PAGE_LIMIT,
    CursorQuery,
    IdempotencyKeyHeader,
    IfMatchHeader,
    LimitQuery,
    TenantHeader,
    idempotent_request,
    mutation_response,
    require_properties,
)
from app.api.v1.schemas import (
    DeleteConfirmationIn,
    PageMetaOut,
    RatingOut,
    RiskCloseIn,
    RiskCreateIn,
    RiskDetailOut,
    RiskStatusChangeIn,
    RiskSummaryListOut,
    RiskSummaryOut,
    RiskTransferIn,
    RiskUnitLinkOut,
    RiskUpdateIn,
    UnitRefOut,
    UserSummaryOut,
)
from app.api.v1.units import API_UNIT_TYPE, DB_UNIT_TYPE
from app.application.idempotency import IdempotentRequest
from app.application.pagination import Page
from app.application.risks import (
    UNSET,
    NewDraft,
    OwnershipTransfer,
    RegisterQuery,
    RiskChanges,
    api_status,
    review_overdue_today,
)
from app.domain.risks import RegisterSort, Status, is_review_overdue
from app.infrastructure.db.enums import AssessmentType, RiskStatus
from app.infrastructure.db.repositories.risks import RatingRecord, RiskRecord, UserRecord
from app.infrastructure.db.repositories.units import UnitRefRecord

router = APIRouter(tags=["Risks"])

UnitTypePath = Annotated[Literal["PROGRAM", "PROJECT"], Path(alias="unitType")]
UnitIdPath = Annotated[uuid.UUID, Path(alias="unitId")]
RiskIdPath = Annotated[uuid.UUID, Path(alias="riskId")]
StatusQuery = Annotated[
    Literal["DRAFT", "OPEN", "MITIGATING", "ACCEPTED", "CLOSED"] | None, Query(alias="status")
]
SearchQuery = Annotated[str | None, Query(alias="search", max_length=200)]
SortQuery = Annotated[RegisterSort, Query(alias="sort")]
DirectionQuery = Annotated[Literal["asc", "desc"], Query(alias="direction")]


# --------------------------------------------------------------------------- mapping


def unit_ref_out(ref: UnitRefRecord) -> UnitRefOut:
    return UnitRefOut(
        id=ref.id,
        unit_type=API_UNIT_TYPE[ref.unit_type],  # type: ignore[arg-type]
        code=ref.code,
        name=ref.name,
    )


def user_out(user: UserRecord) -> UserSummaryOut:
    return UserSummaryOut(
        id=user.id, display_name=user.display_name, email=user.email, is_active=user.is_active
    )


def rating_out(rating: RatingRecord | None) -> RatingOut | None:
    if rating is None:
        return None
    saved = rating.saved_zone.value.upper()
    # Aktuel farve fra enhedens gældende matrix (MAT-021); findes der ingen gældende matrix,
    # er den gemte farve den eneste data-baserede farve (aldrig scoreintervaller, MAT-007).
    current = rating.current_zone.value.upper() if rating.current_zone else saved
    return RatingOut(
        probability=rating.probability,
        impact=rating.impact,
        rationale=rating.rationale,
        score=rating.score,
        saved_color=saved,  # type: ignore[arg-type]
        current_color=current,  # type: ignore[arg-type]
    )


def _summary_fields(risk: RiskRecord, today: date) -> dict[str, Any]:
    status = api_status(risk.status)
    values = risk.current.values if risk.current else {}
    return {
        "id": risk.id,
        "risk_code": risk.business_id,
        "title": risk.title,
        "status": status.value,
        "owner_unit": unit_ref_out(risk.owner_unit),
        "objective": to_objective_out(risk.objective) if risk.objective else None,
        "category": to_category_out(risk.category) if risk.category else None,
        "owner": user_out(risk.owner) if risk.owner else None,
        "residual": rating_out(values.get(AssessmentType.RESIDUAL)),
        "next_review_date": risk.next_review_date,
        "is_review_overdue": is_review_overdue(status, risk.next_review_date, today),
        "is_draft": risk.status is RiskStatus.DRAFT,
        "created_at": risk.created_at,
        "updated_at": risk.updated_at,
        "version": risk.version,
        "last_assessed_at": risk.current.assessed_at if risk.current else None,
        "deleted_at": risk.deleted_at,
        "deleted_by": user_out(risk.deleted_by) if risk.deleted_by else None,
    }


def to_summary_out(risk: RiskRecord, today: date) -> RiskSummaryOut:
    return RiskSummaryOut(**_summary_fields(risk, today))


def to_detail_out(risk: RiskRecord, today: date | None = None) -> RiskDetailOut:
    values = risk.current.values if risk.current else {}
    return RiskDetailOut(
        **_summary_fields(risk, today or review_overdue_today()),
        # 04 kræver en streng; API'et opretter aldrig en risiko uden Risk Event (RSK-001).
        risk_event=risk.risk_event or "",
        cause=risk.cause,
        consequence=risk.consequence,
        inherent=rating_out(values.get(AssessmentType.INHERENT)),
        target=rating_out(values.get(AssessmentType.TARGET)),
        linked_units=[
            RiskUnitLinkOut(id=link.id, unit=unit_ref_out(link.unit), created_at=link.linked_at)
            for link in risk.linked_units
        ],
        closed_at=risk.closed_at,
        closure_reason=risk.closure_reason,
        is_deleted=risk.is_deleted,
    )


def _detail_body(risk: RiskRecord) -> dict[str, Any]:
    return to_detail_out(risk).model_dump(mode="json", by_alias=True)


def _list_out(page: Page[RiskRecord]) -> RiskSummaryListOut:
    today = review_overdue_today()
    return RiskSummaryListOut(
        items=[to_summary_out(r, today) for r in page.items],
        meta=PageMetaOut(limit=page.limit, next_cursor=page.next_cursor, has_more=page.has_more),
    )


def _lifecycle_request(
    key: str, operation_id: str, risk_id: uuid.UUID, version: int, body: Any = None
) -> IdempotentRequest:
    # If-Match indgår i fingeraftrykket: samme nøgle med en anden version er en anden request.
    payload: dict[str, Any] = {"ifMatch": version}
    if body is not None:
        payload["body"] = body.model_dump(mode="json", by_alias=True, exclude_unset=True)
    return IdempotentRequest(
        key=key, operation_id=operation_id, path_params={"riskId": str(risk_id)}, payload=payload
    )


# --------------------------------------------------------------------------- lister


@router.get(
    "/units/{unitType}/{unitId}/risks",
    operation_id="listOwnedRisks",
    response_model=RiskSummaryListOut,
)
async def list_owned_risks(
    unit_type: UnitTypePath,
    unit_id: UnitIdPath,
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: RiskServiceDep,
    limit: LimitQuery = DEFAULT_PAGE_LIMIT,
    cursor: CursorQuery = None,
    search: SearchQuery = None,
    status: StatusQuery = None,
    sort: SortQuery = RegisterSort.RISK_CODE,
    direction: DirectionQuery = "asc",
) -> RiskSummaryListOut:
    page = await service.list_owned(
        identity,
        x_tenant_id,
        DB_UNIT_TYPE[unit_type],
        unit_id,
        RegisterQuery(
            search=search or None,
            status=Status(status) if status else None,
            sort=sort,
            descending=direction == "desc",
            limit=limit,
            cursor=cursor,
        ),
    )
    return _list_out(page)


@router.get(
    "/units/{unitType}/{unitId}/trash",
    operation_id="listDeletedRisks",
    response_model=RiskSummaryListOut,
)
async def list_deleted_risks(
    unit_type: UnitTypePath,
    unit_id: UnitIdPath,
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: RiskServiceDep,
    limit: LimitQuery = DEFAULT_PAGE_LIMIT,
    cursor: CursorQuery = None,
) -> RiskSummaryListOut:
    page = await service.list_deleted(
        identity, x_tenant_id, DB_UNIT_TYPE[unit_type], unit_id, limit, cursor
    )
    return _list_out(page)


# --------------------------------------------------------------------------- kladde og detalje


@router.post(
    "/units/{unitType}/{unitId}/risks",
    operation_id="createRiskDraft",
    status_code=201,
    response_model=RiskDetailOut,
    response_class=JSONResponse,
)
async def create_risk_draft(
    unit_type: UnitTypePath,
    unit_id: UnitIdPath,
    x_tenant_id: TenantHeader,
    idempotency_key: IdempotencyKeyHeader,
    body: RiskCreateIn,
    identity: IdentityDep,
    service: RiskServiceDep,
) -> JSONResponse:
    result = await service.create_draft(
        identity,
        x_tenant_id,
        DB_UNIT_TYPE[unit_type],
        unit_id,
        idempotent_request(
            idempotency_key,
            "createRiskDraft",
            {"unitType": unit_type, "unitId": str(unit_id)},
            body,
        ),
        NewDraft(
            title=body.title,
            risk_event=body.risk_event,
            cause=body.cause,
            consequence=body.consequence,
            objective_id=body.objective_id,
            category_id=body.category_id,
            owner_user_id=body.owner_user_id,
            next_review_date=body.next_review_date,
        ),
        _detail_body,
    )
    return mutation_response(result)


@router.get("/risks/{riskId}", operation_id="getRisk", response_model=RiskDetailOut)
async def get_risk(
    risk_id: RiskIdPath,
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: RiskServiceDep,
) -> RiskDetailOut:
    return to_detail_out(await service.get(identity, x_tenant_id, risk_id))


@router.patch("/risks/{riskId}", operation_id="updateRisk", response_model=RiskDetailOut)
async def update_risk(
    risk_id: RiskIdPath,
    x_tenant_id: TenantHeader,
    if_match: IfMatchHeader,
    body: RiskUpdateIn,
    identity: IdentityDep,
    service: RiskServiceDep,
) -> RiskDetailOut:
    fields = require_properties(body)

    def pick(name: str) -> Any:
        return getattr(body, name) if name in fields else UNSET

    changes = RiskChanges(
        title=pick("title"),
        risk_event=pick("risk_event"),
        cause=pick("cause"),
        consequence=pick("consequence"),
        objective_id=pick("objective_id"),
        category_id=pick("category_id"),
        owner_user_id=pick("owner_user_id"),
        next_review_date=pick("next_review_date"),
    )
    record = await service.update(identity, x_tenant_id, risk_id, parse_if_match(if_match), changes)
    return to_detail_out(record)


@router.delete("/risks/{riskId}", operation_id="softDeleteRisk", status_code=204)
async def soft_delete_risk(
    risk_id: RiskIdPath,
    x_tenant_id: TenantHeader,
    if_match: IfMatchHeader,
    body: DeleteConfirmationIn,
    identity: IdentityDep,
    service: RiskServiceDep,
) -> Response:
    await service.soft_delete(identity, x_tenant_id, risk_id, parse_if_match(if_match), body.reason)
    return Response(status_code=204)


# --------------------------------------------------------------------------- livscyklus


@router.post(
    "/risks/{riskId}/activate",
    operation_id="activateRisk",
    response_model=RiskDetailOut,
    response_class=JSONResponse,
)
async def activate_risk(
    risk_id: RiskIdPath,
    x_tenant_id: TenantHeader,
    if_match: IfMatchHeader,
    idempotency_key: IdempotencyKeyHeader,
    identity: IdentityDep,
    service: RiskServiceDep,
) -> JSONResponse:
    version = parse_if_match(if_match)
    result = await service.activate(
        identity,
        x_tenant_id,
        risk_id,
        version,
        _lifecycle_request(idempotency_key, "activateRisk", risk_id, version),
        _detail_body,
    )
    return mutation_response(result)


@router.post(
    "/risks/{riskId}/status",
    operation_id="changeRiskStatus",
    response_model=RiskDetailOut,
    response_class=JSONResponse,
)
async def change_risk_status(
    risk_id: RiskIdPath,
    x_tenant_id: TenantHeader,
    if_match: IfMatchHeader,
    idempotency_key: IdempotencyKeyHeader,
    body: RiskStatusChangeIn,
    identity: IdentityDep,
    service: RiskServiceDep,
) -> JSONResponse:
    version = parse_if_match(if_match)
    result = await service.change_status(
        identity,
        x_tenant_id,
        risk_id,
        version,
        _lifecycle_request(idempotency_key, "changeRiskStatus", risk_id, version, body),
        Status(body.status),
        body.reason,
        _detail_body,
    )
    return mutation_response(result)


@router.post(
    "/risks/{riskId}/close",
    operation_id="closeRisk",
    response_model=RiskDetailOut,
    response_class=JSONResponse,
)
async def close_risk(
    risk_id: RiskIdPath,
    x_tenant_id: TenantHeader,
    if_match: IfMatchHeader,
    idempotency_key: IdempotencyKeyHeader,
    body: RiskCloseIn,
    identity: IdentityDep,
    service: RiskServiceDep,
) -> JSONResponse:
    version = parse_if_match(if_match)
    result = await service.close(
        identity,
        x_tenant_id,
        risk_id,
        version,
        _lifecycle_request(idempotency_key, "closeRisk", risk_id, version, body),
        body.reason,
        body.closed_on,
        _detail_body,
    )
    return mutation_response(result)


@router.post(
    "/risks/{riskId}/reopen",
    operation_id="reopenRisk",
    response_model=RiskDetailOut,
    response_class=JSONResponse,
)
async def reopen_risk(
    risk_id: RiskIdPath,
    x_tenant_id: TenantHeader,
    if_match: IfMatchHeader,
    idempotency_key: IdempotencyKeyHeader,
    identity: IdentityDep,
    service: RiskServiceDep,
) -> JSONResponse:
    version = parse_if_match(if_match)
    result = await service.reopen(
        identity,
        x_tenant_id,
        risk_id,
        version,
        _lifecycle_request(idempotency_key, "reopenRisk", risk_id, version),
        _detail_body,
    )
    return mutation_response(result)


@router.post(
    "/risks/{riskId}/restore",
    operation_id="restoreRisk",
    response_model=RiskDetailOut,
    response_class=JSONResponse,
)
async def restore_risk(
    risk_id: RiskIdPath,
    x_tenant_id: TenantHeader,
    if_match: IfMatchHeader,
    idempotency_key: IdempotencyKeyHeader,
    identity: IdentityDep,
    service: RiskServiceDep,
) -> JSONResponse:
    version = parse_if_match(if_match)
    result = await service.restore(
        identity,
        x_tenant_id,
        risk_id,
        version,
        _lifecycle_request(idempotency_key, "restoreRisk", risk_id, version),
        _detail_body,
    )
    return mutation_response(result)


# --------------------------------------------------------------------------- Fase 7


@router.get(
    "/units/{unitType}/{unitId}/linked-risks",
    operation_id="listLinkedRisks",
    response_model=RiskSummaryListOut,
)
async def list_linked_risks(
    unit_type: UnitTypePath,
    unit_id: UnitIdPath,
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: RiskServiceDep,
    limit: LimitQuery = DEFAULT_PAGE_LIMIT,
    cursor: CursorQuery = None,
    search: SearchQuery = None,
    status: StatusQuery = None,
    sort: SortQuery = RegisterSort.RISK_CODE,
    direction: DirectionQuery = "asc",
) -> RiskSummaryListOut:
    page = await service.list_linked(
        identity,
        x_tenant_id,
        DB_UNIT_TYPE[unit_type],
        unit_id,
        RegisterQuery(
            search=search or None,
            status=Status(status) if status else None,
            sort=sort,
            descending=direction == "desc",
            limit=limit,
            cursor=cursor,
        ),
    )
    return _list_out(page)


@router.post(
    "/risks/{riskId}/transfer",
    operation_id="transferRiskOwnership",
    response_model=RiskDetailOut,
    response_class=JSONResponse,
)
async def transfer_risk_ownership(
    risk_id: RiskIdPath,
    x_tenant_id: TenantHeader,
    if_match: IfMatchHeader,
    idempotency_key: IdempotencyKeyHeader,
    body: RiskTransferIn,
    identity: IdentityDep,
    service: RiskServiceDep,
) -> JSONResponse:
    version = parse_if_match(if_match)
    result = await service.transfer(
        identity,
        x_tenant_id,
        risk_id,
        version,
        _lifecycle_request(idempotency_key, "transferRiskOwnership", risk_id, version, body),
        OwnershipTransfer(
            new_owner_unit_type=DB_UNIT_TYPE[body.new_owner_unit_type],
            new_owner_unit_id=body.new_owner_unit_id,
            objective_id=body.objective_id,
            category_id=body.category_id,
            reason=body.reason,
        ),
        _detail_body,
    )
    return mutation_response(result)
