"""Enhedsmedlemmer (04: /units/{unitType}/{unitId}/members[/{memberId}])."""

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Path
from fastapi.responses import JSONResponse

from app.api.auth import IdentityDep
from app.api.dependencies import UnitMemberServiceDep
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
    PageMetaOut,
    UnitMemberCreateIn,
    UnitMemberListOut,
    UnitMemberOut,
    UnitMemberUpdateIn,
    UserSummaryOut,
)
from app.api.v1.units import DB_UNIT_TYPE
from app.application.unit_members import UnitMemberChanges, api_unit_role
from app.domain.policy import UnitRoleName
from app.infrastructure.db.enums import UserStatus
from app.infrastructure.db.repositories.unit_members import UnitMemberRecord

router = APIRouter(prefix="/units/{unitType}/{unitId}/members", tags=["Units"])

UnitTypePath = Annotated[Literal["PROGRAM", "PROJECT"], Path(alias="unitType")]
UnitIdPath = Annotated[uuid.UUID, Path(alias="unitId")]
MemberIdPath = Annotated[uuid.UUID, Path(alias="memberId")]


def to_unit_member_out(record: UnitMemberRecord) -> UnitMemberOut:
    return UnitMemberOut(
        id=record.user_id,
        user=UserSummaryOut(
            id=record.user_id,
            display_name=record.display_name,
            email=record.email,
            is_active=record.user_status == UserStatus.ACTIVE,
        ),
        role=api_unit_role(record.role).value,
        is_active=record.is_active,
        version=record.version,
    )


def _body(record: UnitMemberRecord) -> dict[str, Any]:
    return to_unit_member_out(record).model_dump(mode="json", by_alias=True)


@router.get("", operation_id="listUnitMembers", response_model=UnitMemberListOut)
async def list_unit_members(
    unit_type: UnitTypePath,
    unit_id: UnitIdPath,
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: UnitMemberServiceDep,
    limit: LimitQuery = DEFAULT_PAGE_LIMIT,
    cursor: CursorQuery = None,
) -> UnitMemberListOut:
    page = await service.list_members(
        identity, x_tenant_id, DB_UNIT_TYPE[unit_type], unit_id, limit, cursor
    )
    return UnitMemberListOut(
        items=[to_unit_member_out(r) for r in page.items],
        meta=PageMetaOut(limit=page.limit, next_cursor=page.next_cursor, has_more=page.has_more),
    )


@router.post(
    "",
    operation_id="createUnitMember",
    status_code=201,
    response_model=UnitMemberOut,
    response_class=JSONResponse,
)
async def create_unit_member(
    unit_type: UnitTypePath,
    unit_id: UnitIdPath,
    x_tenant_id: TenantHeader,
    idempotency_key: IdempotencyKeyHeader,
    body: UnitMemberCreateIn,
    identity: IdentityDep,
    service: UnitMemberServiceDep,
) -> JSONResponse:
    request = idempotent_request(
        idempotency_key,
        "createUnitMember",
        {"unitType": unit_type, "unitId": str(unit_id)},
        body,
    )
    result = await service.create_member(
        identity,
        x_tenant_id,
        DB_UNIT_TYPE[unit_type],
        unit_id,
        request,
        body.user_id,
        UnitRoleName(body.role),
        _body,
    )
    return mutation_response(result)


@router.patch("/{memberId}", operation_id="updateUnitMember", response_model=UnitMemberOut)
async def update_unit_member(
    unit_type: UnitTypePath,
    unit_id: UnitIdPath,
    member_id: MemberIdPath,
    x_tenant_id: TenantHeader,
    if_match: IfMatchHeader,
    body: UnitMemberUpdateIn,
    identity: IdentityDep,
    service: UnitMemberServiceDep,
) -> UnitMemberOut:
    expected_version = parse_if_match(if_match)
    fields = require_properties(body)
    changes = UnitMemberChanges(
        role=UnitRoleName(body.role) if "role" in fields else None,
        is_active=body.is_active if "is_active" in fields else None,
    )
    record = await service.update_member(
        identity,
        x_tenant_id,
        DB_UNIT_TYPE[unit_type],
        unit_id,
        member_id,
        expected_version,
        changes,
    )
    return to_unit_member_out(record)
