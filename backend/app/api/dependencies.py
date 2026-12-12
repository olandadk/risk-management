"""Fælles FastAPI-dependencies. Services oprettes af app-factory og ligger på `app.state`."""

from typing import Annotated

from fastapi import Depends, Request

from app.application.health import ReadinessService
from app.application.identity import IdentityService
from app.application.members import TenantMemberService
from app.application.tenants import TenantService
from app.application.unit_members import UnitMemberService
from app.application.units import UnitService


def get_readiness_service(request: Request) -> ReadinessService:
    service = request.app.state.readiness_service
    assert isinstance(service, ReadinessService)  # noqa: S101 – sat af app-factory
    return service


def get_identity_service(request: Request) -> IdentityService:
    service = request.app.state.identity_service
    assert isinstance(service, IdentityService)  # noqa: S101
    return service


def get_tenant_service(request: Request) -> TenantService:
    service = request.app.state.tenant_service
    assert isinstance(service, TenantService)  # noqa: S101
    return service


def get_tenant_member_service(request: Request) -> TenantMemberService:
    service = request.app.state.tenant_member_service
    assert isinstance(service, TenantMemberService)  # noqa: S101
    return service


def get_unit_service(request: Request) -> UnitService:
    service = request.app.state.unit_service
    assert isinstance(service, UnitService)  # noqa: S101
    return service


def get_unit_member_service(request: Request) -> UnitMemberService:
    service = request.app.state.unit_member_service
    assert isinstance(service, UnitMemberService)  # noqa: S101
    return service


ReadinessServiceDep = Annotated[ReadinessService, Depends(get_readiness_service)]
IdentityServiceDep = Annotated[IdentityService, Depends(get_identity_service)]
TenantServiceDep = Annotated[TenantService, Depends(get_tenant_service)]
TenantMemberServiceDep = Annotated[TenantMemberService, Depends(get_tenant_member_service)]
UnitServiceDep = Annotated[UnitService, Depends(get_unit_service)]
UnitMemberServiceDep = Annotated[UnitMemberService, Depends(get_unit_member_service)]
