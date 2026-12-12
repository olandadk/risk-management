"""Fælles FastAPI-dependencies. Services oprettes af app-factory og ligger på `app.state`."""

from typing import Annotated

from fastapi import Depends, Request

from app.application.health import ReadinessService
from app.application.identity import IdentityService
from app.application.tenants import TenantService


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


ReadinessServiceDep = Annotated[ReadinessService, Depends(get_readiness_service)]
IdentityServiceDep = Annotated[IdentityService, Depends(get_identity_service)]
TenantServiceDep = Annotated[TenantService, Depends(get_tenant_service)]
