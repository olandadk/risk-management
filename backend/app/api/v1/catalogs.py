"""Risk Objectives og risikokategorier (04 tag Catalogs).

`/tenants/{tenantId}/risk-objectives`, `/units/{unitType}/{unitId}/risk-objectives`,
`/risk-objectives/{objectiveId}` og de tilsvarende `risk-categories`-operationer.
"""

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Path
from fastapi.responses import JSONResponse

from app.api.auth import IdentityDep
from app.api.dependencies import CategoryServiceDep, ObjectiveServiceDep
from app.api.headers import parse_if_match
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
    CatalogUpdateIn,
    PageMetaOut,
    RiskCategoryIn,
    RiskCategoryListOut,
    RiskCategoryOut,
    RiskCategoryUpdateIn,
    RiskObjectiveIn,
    RiskObjectiveListOut,
    RiskObjectiveOut,
)
from app.api.v1.units import DB_UNIT_TYPE
from app.application.catalogs import UNSET, ItemChanges, NewItem, scope_of
from app.application.pagination import Page
from app.infrastructure.db.repositories.catalogs import CatalogItemRecord

router = APIRouter(tags=["Catalogs"])

TenantIdPath = Annotated[uuid.UUID, Path(alias="tenantId")]
UnitTypePath = Annotated[Literal["PROGRAM", "PROJECT"], Path(alias="unitType")]
UnitIdPath = Annotated[uuid.UUID, Path(alias="unitId")]
ObjectiveIdPath = Annotated[uuid.UUID, Path(alias="objectiveId")]
CategoryIdPath = Annotated[uuid.UUID, Path(alias="categoryId")]


def to_objective_out(record: CatalogItemRecord) -> RiskObjectiveOut:
    return RiskObjectiveOut(
        id=record.id,
        name=record.name,
        description=record.description,
        scope_type=scope_of(record).value,
        scope_id=record.unit_id,
        is_active=record.is_active,
        version=record.version,
    )


def to_category_out(record: CatalogItemRecord) -> RiskCategoryOut:
    return RiskCategoryOut(
        **to_objective_out(record).model_dump(),
        parent_tenant_category_id=record.parent_category_id,
    )


def _meta(page: Page[CatalogItemRecord]) -> PageMetaOut:
    return PageMetaOut(limit=page.limit, next_cursor=page.next_cursor, has_more=page.has_more)


def _objective_body(record: CatalogItemRecord) -> dict[str, Any]:
    return to_objective_out(record).model_dump(mode="json", by_alias=True)


def _category_body(record: CatalogItemRecord) -> dict[str, Any]:
    return to_category_out(record).model_dump(mode="json", by_alias=True)


def _changes(body: CatalogUpdateIn) -> ItemChanges:
    fields = require_properties(body)
    parent: Any = UNSET
    if isinstance(body, RiskCategoryUpdateIn) and "parent_tenant_category_id" in fields:
        parent = body.parent_tenant_category_id
    return ItemChanges(
        name=body.name if "name" in fields else UNSET,
        description=body.description if "description" in fields else UNSET,
        is_active=body.is_active if "is_active" in fields else UNSET,
        parent_tenant_category_id=parent,
    )


# --------------------------------------------------------------------------- Risk Objectives


@router.get(
    "/tenants/{tenantId}/risk-objectives",
    operation_id="listTenantObjectives",
    response_model=RiskObjectiveListOut,
)
async def list_tenant_objectives(
    tenant_id: TenantIdPath,
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: ObjectiveServiceDep,
    limit: LimitQuery = DEFAULT_PAGE_LIMIT,
    cursor: CursorQuery = None,
) -> RiskObjectiveListOut:
    page = await service.list_tenant(identity, x_tenant_id, tenant_id, limit, cursor)
    return RiskObjectiveListOut(items=[to_objective_out(r) for r in page.items], meta=_meta(page))


@router.post(
    "/tenants/{tenantId}/risk-objectives",
    operation_id="createTenantObjective",
    status_code=201,
    response_model=RiskObjectiveOut,
    response_class=JSONResponse,
)
async def create_tenant_objective(
    tenant_id: TenantIdPath,
    x_tenant_id: TenantHeader,
    idempotency_key: IdempotencyKeyHeader,
    body: RiskObjectiveIn,
    identity: IdentityDep,
    service: ObjectiveServiceDep,
) -> JSONResponse:
    result = await service.create_tenant(
        identity,
        x_tenant_id,
        tenant_id,
        idempotent_request(
            idempotency_key, "createTenantObjective", {"tenantId": str(tenant_id)}, body
        ),
        NewItem(name=body.name, description=body.description),
        _objective_body,
    )
    return mutation_response(result)


@router.get(
    "/units/{unitType}/{unitId}/risk-objectives",
    operation_id="listUnitObjectives",
    response_model=RiskObjectiveListOut,
)
async def list_unit_objectives(
    unit_type: UnitTypePath,
    unit_id: UnitIdPath,
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: ObjectiveServiceDep,
    limit: LimitQuery = DEFAULT_PAGE_LIMIT,
    cursor: CursorQuery = None,
) -> RiskObjectiveListOut:
    page = await service.list_unit(
        identity, x_tenant_id, DB_UNIT_TYPE[unit_type], unit_id, limit, cursor
    )
    return RiskObjectiveListOut(items=[to_objective_out(r) for r in page.items], meta=_meta(page))


@router.post(
    "/units/{unitType}/{unitId}/risk-objectives",
    operation_id="createUnitObjective",
    status_code=201,
    response_model=RiskObjectiveOut,
    response_class=JSONResponse,
)
async def create_unit_objective(
    unit_type: UnitTypePath,
    unit_id: UnitIdPath,
    x_tenant_id: TenantHeader,
    idempotency_key: IdempotencyKeyHeader,
    body: RiskObjectiveIn,
    identity: IdentityDep,
    service: ObjectiveServiceDep,
) -> JSONResponse:
    result = await service.create_unit(
        identity,
        x_tenant_id,
        DB_UNIT_TYPE[unit_type],
        unit_id,
        idempotent_request(
            idempotency_key,
            "createUnitObjective",
            {"unitType": unit_type, "unitId": str(unit_id)},
            body,
        ),
        NewItem(name=body.name, description=body.description),
        _objective_body,
    )
    return mutation_response(result)


@router.patch(
    "/risk-objectives/{objectiveId}",
    operation_id="updateObjective",
    response_model=RiskObjectiveOut,
)
async def update_objective(
    objective_id: ObjectiveIdPath,
    x_tenant_id: TenantHeader,
    if_match: IfMatchHeader,
    body: CatalogUpdateIn,
    identity: IdentityDep,
    service: ObjectiveServiceDep,
) -> RiskObjectiveOut:
    changes = _changes(body)
    record = await service.update(
        identity, x_tenant_id, objective_id, parse_if_match(if_match), changes
    )
    return to_objective_out(record)


# --------------------------------------------------------------------------- risikokategorier


@router.get(
    "/tenants/{tenantId}/risk-categories",
    operation_id="listTenantCategories",
    response_model=RiskCategoryListOut,
)
async def list_tenant_categories(
    tenant_id: TenantIdPath,
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: CategoryServiceDep,
    limit: LimitQuery = DEFAULT_PAGE_LIMIT,
    cursor: CursorQuery = None,
) -> RiskCategoryListOut:
    page = await service.list_tenant(identity, x_tenant_id, tenant_id, limit, cursor)
    return RiskCategoryListOut(items=[to_category_out(r) for r in page.items], meta=_meta(page))


@router.post(
    "/tenants/{tenantId}/risk-categories",
    operation_id="createTenantCategory",
    status_code=201,
    response_model=RiskCategoryOut,
    response_class=JSONResponse,
)
async def create_tenant_category(
    tenant_id: TenantIdPath,
    x_tenant_id: TenantHeader,
    idempotency_key: IdempotencyKeyHeader,
    body: RiskCategoryIn,
    identity: IdentityDep,
    service: CategoryServiceDep,
) -> JSONResponse:
    result = await service.create_tenant(
        identity,
        x_tenant_id,
        tenant_id,
        idempotent_request(
            idempotency_key, "createTenantCategory", {"tenantId": str(tenant_id)}, body
        ),
        NewItem(
            name=body.name,
            description=body.description,
            parent_tenant_category_id=body.parent_tenant_category_id,
        ),
        _category_body,
    )
    return mutation_response(result)


@router.get(
    "/units/{unitType}/{unitId}/risk-categories",
    operation_id="listUnitCategories",
    response_model=RiskCategoryListOut,
)
async def list_unit_categories(
    unit_type: UnitTypePath,
    unit_id: UnitIdPath,
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: CategoryServiceDep,
    limit: LimitQuery = DEFAULT_PAGE_LIMIT,
    cursor: CursorQuery = None,
) -> RiskCategoryListOut:
    page = await service.list_unit(
        identity, x_tenant_id, DB_UNIT_TYPE[unit_type], unit_id, limit, cursor
    )
    return RiskCategoryListOut(items=[to_category_out(r) for r in page.items], meta=_meta(page))


@router.post(
    "/units/{unitType}/{unitId}/risk-categories",
    operation_id="createUnitCategory",
    status_code=201,
    response_model=RiskCategoryOut,
    response_class=JSONResponse,
)
async def create_unit_category(
    unit_type: UnitTypePath,
    unit_id: UnitIdPath,
    x_tenant_id: TenantHeader,
    idempotency_key: IdempotencyKeyHeader,
    body: RiskCategoryIn,
    identity: IdentityDep,
    service: CategoryServiceDep,
) -> JSONResponse:
    result = await service.create_unit(
        identity,
        x_tenant_id,
        DB_UNIT_TYPE[unit_type],
        unit_id,
        idempotent_request(
            idempotency_key,
            "createUnitCategory",
            {"unitType": unit_type, "unitId": str(unit_id)},
            body,
        ),
        NewItem(
            name=body.name,
            description=body.description,
            parent_tenant_category_id=body.parent_tenant_category_id,
        ),
        _category_body,
    )
    return mutation_response(result)


@router.patch(
    "/risk-categories/{categoryId}",
    operation_id="updateCategory",
    response_model=RiskCategoryOut,
)
async def update_category(
    category_id: CategoryIdPath,
    x_tenant_id: TenantHeader,
    if_match: IfMatchHeader,
    body: RiskCategoryUpdateIn,
    identity: IdentityDep,
    service: CategoryServiceDep,
) -> RiskCategoryOut:
    changes = _changes(body)
    record = await service.update(
        identity, x_tenant_id, category_id, parse_if_match(if_match), changes
    )
    return to_category_out(record)
