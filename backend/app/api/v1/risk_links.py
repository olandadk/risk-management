"""Tilknytninger (04 tag Risks): `listRiskUnitLinks`, `createRiskUnitLink`, `deleteRiskUnitLink`.

`deleteRiskUnitLink` har ingen `If-Match` i 04 (CLAUDE.md §3-undtagelse).
"""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Path, Response
from fastapi.responses import JSONResponse

from app.api.auth import IdentityDep
from app.api.dependencies import RiskLinkServiceDep
from app.api.v1.common import (
    DEFAULT_PAGE_LIMIT,
    CursorQuery,
    IdempotencyKeyHeader,
    LimitQuery,
    TenantHeader,
    idempotent_request,
    mutation_response,
)
from app.api.v1.risks import unit_ref_out
from app.api.v1.schemas import (
    PageMetaOut,
    RiskUnitLinkCreateIn,
    RiskUnitLinkListOut,
    RiskUnitLinkOut,
)
from app.api.v1.units import DB_UNIT_TYPE
from app.infrastructure.db.repositories.risks import LinkRecord

router = APIRouter(tags=["Risks"])

RiskIdPath = Annotated[uuid.UUID, Path(alias="riskId")]
LinkIdPath = Annotated[uuid.UUID, Path(alias="linkId")]


def to_link_out(link: LinkRecord) -> RiskUnitLinkOut:
    return RiskUnitLinkOut(id=link.id, unit=unit_ref_out(link.unit), created_at=link.linked_at)


def _link_body(link: LinkRecord) -> dict[str, Any]:
    return to_link_out(link).model_dump(mode="json", by_alias=True)


@router.get(
    "/risks/{riskId}/links",
    operation_id="listRiskUnitLinks",
    response_model=RiskUnitLinkListOut,
)
async def list_risk_unit_links(
    risk_id: RiskIdPath,
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: RiskLinkServiceDep,
    limit: LimitQuery = DEFAULT_PAGE_LIMIT,
    cursor: CursorQuery = None,
) -> RiskUnitLinkListOut:
    page = await service.list(identity, x_tenant_id, risk_id, limit, cursor)
    return RiskUnitLinkListOut(
        items=[to_link_out(link) for link in page.items],
        meta=PageMetaOut(limit=page.limit, next_cursor=page.next_cursor, has_more=page.has_more),
    )


@router.post(
    "/risks/{riskId}/links",
    operation_id="createRiskUnitLink",
    status_code=201,
    response_model=RiskUnitLinkOut,
    response_class=JSONResponse,
)
async def create_risk_unit_link(
    risk_id: RiskIdPath,
    x_tenant_id: TenantHeader,
    idempotency_key: IdempotencyKeyHeader,
    body: RiskUnitLinkCreateIn,
    identity: IdentityDep,
    service: RiskLinkServiceDep,
) -> JSONResponse:
    result = await service.create(
        identity,
        x_tenant_id,
        risk_id,
        idempotent_request(idempotency_key, "createRiskUnitLink", {"riskId": str(risk_id)}, body),
        DB_UNIT_TYPE[body.unit_type],
        body.unit_id,
        _link_body,
    )
    return mutation_response(result)


@router.delete("/risks/{riskId}/links/{linkId}", operation_id="deleteRiskUnitLink", status_code=204)
async def delete_risk_unit_link(
    risk_id: RiskIdPath,
    link_id: LinkIdPath,
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: RiskLinkServiceDep,
) -> Response:
    await service.delete(identity, x_tenant_id, risk_id, link_id)
    return Response(status_code=204)
