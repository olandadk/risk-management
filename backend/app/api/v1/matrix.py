"""Risikomatrice (04 tag Matrices).

`/tenants/{tenantId}/matrix` og `/units/{unitType}/{unitId}/matrix`.

Farven pr. celle kommer altid fra den publicerede version (MAT-007); `score` = P×I er kun en
visningsværdi (F5-09).
"""

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Path
from fastapi.responses import JSONResponse

from app.api.auth import IdentityDep
from app.api.dependencies import MatrixServiceDep
from app.api.v1.common import (
    IdempotencyKeyHeader,
    TenantHeader,
    idempotent_request,
    mutation_response,
)
from app.api.v1.schemas import (
    MatrixCellOut,
    MatrixLevelIO,
    MatrixVersionCreateIn,
    MatrixVersionOut,
    UnitMatrixCommandIn,
    UserSummaryOut,
)
from app.api.v1.units import DB_UNIT_TYPE
from app.application.matrix import DB_TO_ZONE, MatrixView
from app.domain.matrix import (
    Cell,
    Level,
    MatrixDefinition,
    UnitMatrixMode,
    Zone,
    cell_score,
)
from app.infrastructure.db.enums import MatrixDimension

router = APIRouter(tags=["Matrices"])

TenantIdPath = Annotated[uuid.UUID, Path(alias="tenantId")]
UnitTypePath = Annotated[Literal["PROGRAM", "PROJECT"], Path(alias="unitType")]
UnitIdPath = Annotated[uuid.UUID, Path(alias="unitId")]


def _levels(view: MatrixView, dimension: MatrixDimension) -> list[MatrixLevelIO]:
    return [
        MatrixLevelIO(
            value=level.level,
            label_da=level.label_da,
            label_en=level.label_en,
            description_da=level.description_da,
            description_en=level.description_en,
        )
        for level in view.record.levels
        if level.dimension == dimension
    ]


def to_matrix_out(view: MatrixView) -> MatrixVersionOut:
    record = view.record
    creator = record.created_by
    return MatrixVersionOut(
        id=record.id,
        version_number=record.version_no,
        scope=view.scope.value,
        inherits_tenant_default=view.inherits_tenant_default,
        probability_levels=_levels(view, MatrixDimension.PROBABILITY),
        impact_levels=_levels(view, MatrixDimension.IMPACT),
        cells=[
            MatrixCellOut(
                probability=p,
                impact=i,
                score=cell_score(p, i),
                color=DB_TO_ZONE[zone].value,
            )
            for p, i, zone in record.cells
        ],
        effective_from=record.published_at,
        created_at=record.created_at,
        created_by=UserSummaryOut(
            id=creator.id,
            display_name=creator.display_name,
            email=creator.email,
            is_active=creator.is_active,
        ),
    )


def _body(view: MatrixView) -> dict[str, Any]:
    # `inheritsTenantDefault` er ikke nullable i 04 og udelades derfor på tenantmatrix.
    return to_matrix_out(view).model_dump(mode="json", by_alias=True, exclude_none=True)


def _definition(body: MatrixVersionCreateIn) -> MatrixDefinition:
    def levels(items: list[MatrixLevelIO]) -> tuple[Level, ...]:
        return tuple(
            Level(i.value, i.label_da, i.label_en, i.description_da, i.description_en)
            for i in items
        )

    return MatrixDefinition(
        probability_levels=levels(body.probability_levels),
        impact_levels=levels(body.impact_levels),
        cells=tuple(Cell(c.probability, c.impact, Zone(c.color)) for c in body.cells),
    )


@router.get(
    "/tenants/{tenantId}/matrix",
    operation_id="getTenantMatrix",
    response_model=MatrixVersionOut,
    response_model_exclude_none=True,
)
async def get_tenant_matrix(
    tenant_id: TenantIdPath,
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: MatrixServiceDep,
) -> MatrixVersionOut:
    return to_matrix_out(await service.get_tenant_matrix(identity, x_tenant_id, tenant_id))


@router.post(
    "/tenants/{tenantId}/matrix",
    operation_id="createTenantMatrixVersion",
    status_code=201,
    response_model=MatrixVersionOut,
    response_class=JSONResponse,
)
async def create_tenant_matrix_version(
    tenant_id: TenantIdPath,
    x_tenant_id: TenantHeader,
    idempotency_key: IdempotencyKeyHeader,
    body: MatrixVersionCreateIn,
    identity: IdentityDep,
    service: MatrixServiceDep,
) -> JSONResponse:
    result = await service.create_tenant_version(
        identity,
        x_tenant_id,
        tenant_id,
        idempotent_request(
            idempotency_key, "createTenantMatrixVersion", {"tenantId": str(tenant_id)}, body
        ),
        _definition(body),
        _body,
    )
    return mutation_response(result)


@router.get(
    "/units/{unitType}/{unitId}/matrix",
    operation_id="getEffectiveUnitMatrix",
    response_model=MatrixVersionOut,
    response_model_exclude_none=True,
)
async def get_effective_unit_matrix(
    unit_type: UnitTypePath,
    unit_id: UnitIdPath,
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: MatrixServiceDep,
) -> MatrixVersionOut:
    view = await service.get_unit_matrix(identity, x_tenant_id, DB_UNIT_TYPE[unit_type], unit_id)
    return to_matrix_out(view)


@router.post(
    "/units/{unitType}/{unitId}/matrix",
    operation_id="changeUnitMatrixMode",
    status_code=201,
    response_model=MatrixVersionOut,
    response_class=JSONResponse,
)
async def change_unit_matrix_mode(
    unit_type: UnitTypePath,
    unit_id: UnitIdPath,
    x_tenant_id: TenantHeader,
    idempotency_key: IdempotencyKeyHeader,
    body: UnitMatrixCommandIn,
    identity: IdentityDep,
    service: MatrixServiceDep,
) -> JSONResponse:
    result = await service.change_unit_mode(
        identity,
        x_tenant_id,
        DB_UNIT_TYPE[unit_type],
        unit_id,
        idempotent_request(
            idempotency_key,
            "changeUnitMatrixMode",
            {"unitType": unit_type, "unitId": str(unit_id)},
            body,
        ),
        UnitMatrixMode(body.mode),
        _definition(body.matrix) if body.matrix is not None else None,
        _body,
    )
    return mutation_response(result)
