"""Tenants (04: GET/PATCH /tenants/{tenantId} = getTenant/updateTenant og
POST /tenants/{tenantId}/onboarding/complete = completeTenantOnboarding)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Path
from fastapi.responses import JSONResponse

from app.api.auth import IdentityDep
from app.api.dependencies import TenantServiceDep
from app.api.headers import parse_if_match
from app.api.v1.common import IdempotencyKeyHeader, idempotent_request, mutation_response
from app.api.v1.schemas import (
    BrandingOut,
    OnboardingCompletionIn,
    OperationResultOut,
    TenantOut,
    TenantUpdateIn,
)
from app.application.tenants import UNSET, TenantChanges
from app.domain.errors import RequestValidationFailedError
from app.infrastructure.db.repositories.tenants import TenantRecord

router = APIRouter(prefix="/tenants", tags=["Tenants"])

# X-Tenant-ID er påkrævet og `format: uuid` (04 TenantHeader); kun en selector (ORG-006).
TenantHeader = Annotated[uuid.UUID, Header(alias="X-Tenant-ID")]
IfMatchHeader = Annotated[str, Header(alias="If-Match")]


def _to_out(record: TenantRecord) -> TenantOut:
    return TenantOut(
        id=record.id,
        name=record.name,
        entra_tenant_id=str(record.entra_directory_id) if record.entra_directory_id else None,
        is_active=record.is_active,
        branding=BrandingOut(logo_url=record.logo_url, primary_color=record.primary_color),
        created_at=record.created_at,
        onboarding_completed_at=record.onboarding_completed_at,
        version=record.version,
    )


def _changes(body: TenantUpdateIn) -> TenantChanges:
    fields = body.model_fields_set
    if not fields:
        # 04 TenantUpdate: minProperties 1.
        raise RequestValidationFailedError("body", "At least one property is required")
    branding = body.branding
    branding_fields = branding.model_fields_set if branding is not None else set()
    if "branding" in fields and branding is None:
        raise RequestValidationFailedError("body.branding", "Branding must be an object")
    return TenantChanges(
        name=body.name if "name" in fields else UNSET,
        logo_url=branding.logo_url if branding and "logo_url" in branding_fields else UNSET,
        primary_color=(
            branding.primary_color if branding and "primary_color" in branding_fields else UNSET
        ),
    )


@router.get("/{tenantId}", operation_id="getTenant", response_model=TenantOut)
async def get_tenant(
    tenant_id: Annotated[uuid.UUID, Path(alias="tenantId")],
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: TenantServiceDep,
) -> TenantOut:
    return _to_out(await service.get_tenant(identity, x_tenant_id, tenant_id))


@router.patch("/{tenantId}", operation_id="updateTenant", response_model=TenantOut)
async def update_tenant(
    tenant_id: Annotated[uuid.UUID, Path(alias="tenantId")],
    x_tenant_id: TenantHeader,
    if_match: IfMatchHeader,
    body: TenantUpdateIn,
    identity: IdentityDep,
    service: TenantServiceDep,
) -> TenantOut:
    expected_version = parse_if_match(if_match)
    record = await service.update_tenant(
        identity, x_tenant_id, tenant_id, expected_version, _changes(body)
    )
    return _to_out(record)


@router.post(
    "/{tenantId}/onboarding/complete",
    operation_id="completeTenantOnboarding",
    response_model=OperationResultOut,
    response_class=JSONResponse,
)
async def complete_tenant_onboarding(
    tenant_id: Annotated[uuid.UUID, Path(alias="tenantId")],
    x_tenant_id: TenantHeader,
    idempotency_key: IdempotencyKeyHeader,
    body: OnboardingCompletionIn,
    identity: IdentityDep,
    service: TenantServiceDep,
) -> JSONResponse:
    request = idempotent_request(
        idempotency_key, "completeTenantOnboarding", {"tenantId": str(tenant_id)}, body
    )
    result = await service.complete_onboarding(
        identity, x_tenant_id, tenant_id, request, body.skipped
    )
    return mutation_response(result)
