"""Samlet v1-router. Base path `/api/v1` jf. 04 servers og 06 §3.5."""

from fastapi import APIRouter

from app.api.v1 import (
    actions,
    assessments,
    audit,
    catalogs,
    dashboard,
    follow_up,
    health,
    identity,
    imports,
    matrix,
    members,
    reports,
    risk_links,
    risks,
    tenants,
    unit_members,
    units,
)

API_PREFIX = "/api/v1"

api_router = APIRouter(prefix=API_PREFIX)
api_router.include_router(health.router)
api_router.include_router(identity.router)
api_router.include_router(tenants.router)
api_router.include_router(members.router)
api_router.include_router(members.users_router)
api_router.include_router(units.router)
api_router.include_router(unit_members.router)
api_router.include_router(catalogs.router)
api_router.include_router(matrix.router)
api_router.include_router(risks.router)
api_router.include_router(assessments.router)
api_router.include_router(risk_links.router)
api_router.include_router(actions.router)
api_router.include_router(follow_up.follow_up_router)
api_router.include_router(follow_up.documents_router)
api_router.include_router(dashboard.router)
api_router.include_router(audit.router)
api_router.include_router(imports.router)
api_router.include_router(reports.router)
