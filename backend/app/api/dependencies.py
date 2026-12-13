"""Fælles FastAPI-dependencies. Services oprettes af app-factory og ligger på `app.state`."""

from typing import Annotated

from fastapi import Depends, Request

from app.application.actions import ActionService
from app.application.assessments import AssessmentService
from app.application.audit_log import AuditLogService
from app.application.catalogs import CatalogService
from app.application.dashboard import DashboardService
from app.application.follow_up import DocumentLinkService, FollowUpService
from app.application.health import ReadinessService
from app.application.identity import IdentityService
from app.application.imports import ImportService
from app.application.matrix import MatrixService
from app.application.members import TenantMemberService
from app.application.reports import ReportService
from app.application.risk_links import RiskLinkService
from app.application.risks import RiskService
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


def get_objective_service(request: Request) -> CatalogService:
    service = request.app.state.objective_service
    assert isinstance(service, CatalogService)  # noqa: S101
    return service


def get_category_service(request: Request) -> CatalogService:
    service = request.app.state.category_service
    assert isinstance(service, CatalogService)  # noqa: S101
    return service


def get_matrix_service(request: Request) -> MatrixService:
    service = request.app.state.matrix_service
    assert isinstance(service, MatrixService)  # noqa: S101
    return service


def get_risk_service(request: Request) -> RiskService:
    service = request.app.state.risk_service
    assert isinstance(service, RiskService)  # noqa: S101
    return service


def get_assessment_service(request: Request) -> AssessmentService:
    service = request.app.state.assessment_service
    assert isinstance(service, AssessmentService)  # noqa: S101
    return service


def get_risk_link_service(request: Request) -> RiskLinkService:
    service = request.app.state.risk_link_service
    assert isinstance(service, RiskLinkService)  # noqa: S101
    return service


def get_action_service(request: Request) -> ActionService:
    service = request.app.state.action_service
    assert isinstance(service, ActionService)  # noqa: S101
    return service


def get_follow_up_service(request: Request) -> FollowUpService:
    service = request.app.state.follow_up_service
    assert isinstance(service, FollowUpService)  # noqa: S101
    return service


def get_document_link_service(request: Request) -> DocumentLinkService:
    service = request.app.state.document_link_service
    assert isinstance(service, DocumentLinkService)  # noqa: S101
    return service


ReadinessServiceDep = Annotated[ReadinessService, Depends(get_readiness_service)]
IdentityServiceDep = Annotated[IdentityService, Depends(get_identity_service)]
TenantServiceDep = Annotated[TenantService, Depends(get_tenant_service)]
TenantMemberServiceDep = Annotated[TenantMemberService, Depends(get_tenant_member_service)]
UnitServiceDep = Annotated[UnitService, Depends(get_unit_service)]
UnitMemberServiceDep = Annotated[UnitMemberService, Depends(get_unit_member_service)]
ObjectiveServiceDep = Annotated[CatalogService, Depends(get_objective_service)]
CategoryServiceDep = Annotated[CatalogService, Depends(get_category_service)]
MatrixServiceDep = Annotated[MatrixService, Depends(get_matrix_service)]
RiskServiceDep = Annotated[RiskService, Depends(get_risk_service)]
AssessmentServiceDep = Annotated[AssessmentService, Depends(get_assessment_service)]
RiskLinkServiceDep = Annotated[RiskLinkService, Depends(get_risk_link_service)]
ActionServiceDep = Annotated[ActionService, Depends(get_action_service)]
FollowUpServiceDep = Annotated[FollowUpService, Depends(get_follow_up_service)]
DocumentLinkServiceDep = Annotated[DocumentLinkService, Depends(get_document_link_service)]


def get_dashboard_service(request: Request) -> DashboardService:
    service = request.app.state.dashboard_service
    assert isinstance(service, DashboardService)  # noqa: S101
    return service


def get_audit_log_service(request: Request) -> AuditLogService:
    service = request.app.state.audit_log_service
    assert isinstance(service, AuditLogService)  # noqa: S101
    return service


DashboardServiceDep = Annotated[DashboardService, Depends(get_dashboard_service)]
AuditLogServiceDep = Annotated[AuditLogService, Depends(get_audit_log_service)]


def get_import_service(request: Request) -> ImportService:
    service = request.app.state.import_service
    assert isinstance(service, ImportService)  # noqa: S101
    return service


ImportServiceDep = Annotated[ImportService, Depends(get_import_service)]


def get_report_service(request: Request) -> ReportService:
    service = request.app.state.report_service
    assert isinstance(service, ReportService)  # noqa: S101
    return service


ReportServiceDep = Annotated[ReportService, Depends(get_report_service)]
