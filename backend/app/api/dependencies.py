"""Fælles FastAPI-dependencies."""

from typing import Annotated

from fastapi import Depends, Request

from app.application.health import ReadinessService


def get_readiness_service(request: Request) -> ReadinessService:
    service = request.app.state.readiness_service
    assert isinstance(service, ReadinessService)  # noqa: S101 – sat af app-factory
    return service


ReadinessServiceDep = Annotated[ReadinessService, Depends(get_readiness_service)]
