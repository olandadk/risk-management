"""Tenantmedlemmer (04: /tenants/{tenantId}/members[/{memberId}]) og GDPR-anonymisering
(04: POST /tenants/{tenantId}/users/{userId}/anonymize = anonymizeTenantUser, Fase 12)."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Path
from fastapi.responses import JSONResponse

from app.api.auth import IdentityDep
from app.api.dependencies import TenantMemberServiceDep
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
    AnonymizationRequestIn,
    OperationResultOut,
    PageMetaOut,
    TenantMemberCreateIn,
    TenantMemberListOut,
    TenantMemberOut,
    TenantMemberUpdateIn,
    UserSummaryOut,
)
from app.application.members import (
    NewTenantMember,
    TenantMemberChanges,
    api_role,
)
from app.domain.policy import TenantRoleName
from app.infrastructure.db.repositories.members import TenantMemberRecord

router = APIRouter(prefix="/tenants/{tenantId}/members", tags=["Tenants"])
users_router = APIRouter(prefix="/tenants/{tenantId}/users", tags=["Tenants"])

TenantIdPath = Annotated[uuid.UUID, Path(alias="tenantId")]
MemberIdPath = Annotated[uuid.UUID, Path(alias="memberId")]
UserIdPath = Annotated[uuid.UUID, Path(alias="userId")]


def to_member_out(record: TenantMemberRecord) -> TenantMemberOut:
    return TenantMemberOut(
        id=record.user_id,
        user=UserSummaryOut(
            id=record.user_id,
            display_name=record.display_name,
            email=record.email,
            is_active=record.is_active,
        ),
        role=api_role(record.role).value,
        is_active=record.is_active,
        created_at=record.created_at,
        version=record.version,
    )


def _body(record: TenantMemberRecord) -> dict[str, Any]:
    return to_member_out(record).model_dump(mode="json", by_alias=True)


@router.get("", operation_id="listTenantMembers", response_model=TenantMemberListOut)
async def list_tenant_members(
    tenant_id: TenantIdPath,
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: TenantMemberServiceDep,
    limit: LimitQuery = DEFAULT_PAGE_LIMIT,
    cursor: CursorQuery = None,
) -> TenantMemberListOut:
    page = await service.list_members(identity, x_tenant_id, tenant_id, limit, cursor)
    return TenantMemberListOut(
        items=[to_member_out(r) for r in page.items],
        meta=PageMetaOut(limit=page.limit, next_cursor=page.next_cursor, has_more=page.has_more),
    )


@router.post(
    "",
    operation_id="createTenantMember",
    status_code=201,
    response_model=TenantMemberOut,
    response_class=JSONResponse,
)
async def create_tenant_member(
    tenant_id: TenantIdPath,
    x_tenant_id: TenantHeader,
    idempotency_key: IdempotencyKeyHeader,
    body: TenantMemberCreateIn,
    identity: IdentityDep,
    service: TenantMemberServiceDep,
) -> JSONResponse:
    request = idempotent_request(
        idempotency_key, "createTenantMember", {"tenantId": str(tenant_id)}, body
    )
    result = await service.create_member(
        identity,
        x_tenant_id,
        tenant_id,
        request,
        NewTenantMember(
            entra_object_id=body.entra_object_id,
            display_name=body.display_name,
            email=body.email,
            role=TenantRoleName(body.role),
        ),
        _body,
    )
    return mutation_response(result)


@router.patch("/{memberId}", operation_id="updateTenantMember", response_model=TenantMemberOut)
async def update_tenant_member(
    tenant_id: TenantIdPath,
    member_id: MemberIdPath,
    x_tenant_id: TenantHeader,
    if_match: IfMatchHeader,
    body: TenantMemberUpdateIn,
    identity: IdentityDep,
    service: TenantMemberServiceDep,
) -> TenantMemberOut:
    expected_version = parse_if_match(if_match)
    fields = require_properties(body)
    changes = TenantMemberChanges(
        role=TenantRoleName(body.role) if "role" in fields else None,
        is_active=body.is_active if "is_active" in fields else None,
    )
    record = await service.update_member(
        identity, x_tenant_id, tenant_id, member_id, expected_version, changes
    )
    return to_member_out(record)


@users_router.post(
    "/{userId}/anonymize",
    operation_id="anonymizeTenantUser",
    response_model=OperationResultOut,
    response_class=JSONResponse,
)
async def anonymize_tenant_user(
    tenant_id: TenantIdPath,
    user_id: UserIdPath,
    x_tenant_id: TenantHeader,
    idempotency_key: IdempotencyKeyHeader,
    body: AnonymizationRequestIn,
    identity: IdentityDep,
    service: TenantMemberServiceDep,
) -> JSONResponse:
    request = idempotent_request(
        idempotency_key,
        "anonymizeTenantUser",
        {"tenantId": str(tenant_id), "userId": str(user_id)},
        body,
    )
    result = await service.anonymize_member(
        identity, x_tenant_id, tenant_id, user_id, request, body.reason
    )
    return mutation_response(result)
