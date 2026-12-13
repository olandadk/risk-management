"""FastAPI app-factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import partial

from fastapi import FastAPI

from app.api.problem import UnhandledErrorMiddleware, install_problem_handlers
from app.api.v1.router import api_router
from app.application.actions import ActionService
from app.application.assessments import AssessmentService
from app.application.audit_log import AuditLogService
from app.application.catalogs import CatalogKind, CatalogService
from app.application.dashboard import DashboardService
from app.application.follow_up import DocumentLinkService, FollowUpService
from app.application.health import ReadinessService
from app.application.identity import IdentityService
from app.application.imports import ImportLimits, ImportService
from app.application.matrix import MatrixService
from app.application.members import TenantMemberService
from app.application.reports import ReportLimits, ReportService
from app.application.risk_links import RiskLinkService
from app.application.risks import RiskService
from app.application.tenant_context import TenantContextFactory
from app.application.tenants import TenantService
from app.application.unit_members import UnitMemberService
from app.application.units import UnitService
from app.core.config import Settings, get_settings
from app.core.correlation import CorrelationIdMiddleware
from app.core.logging import configure_logging
from app.core.request_timing import RequestTimingMiddleware
from app.infrastructure.auth.entra import EntraTokenValidator, JwksKeyProvider
from app.infrastructure.database import create_engine, create_session_factory, ping
from app.infrastructure.excel.safety import UploadLimits


def build_token_validator(settings: Settings) -> EntraTokenValidator | None:
    """Uden audience kan tokens ikke valideres; beskyttede endpoints svarer da 401."""
    if not settings.entra_audience:
        return None
    return EntraTokenValidator(
        audience=settings.entra_audience,
        issuer_template=settings.entra_issuer_template,
        required_scope=settings.entra_required_scope,
        key_provider=JwksKeyProvider(settings.entra_jwks_url),
        allowed_tenant_ids=settings.entra_allowed_tenant_ids,
        clock_skew_seconds=settings.entra_clock_skew_seconds,
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    engine = (
        create_engine(settings.database_url.get_secret_value())
        if settings.database_url is not None
        else None
    )
    resolver_engine = (
        create_engine(settings.identity_resolver_database_url.get_secret_value(), pool_size=2)
        if settings.identity_resolver_database_url is not None
        else None
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        for eng in (engine, resolver_engine):
            if eng is not None:
                await eng.dispose()

    # Kontrakten er docs/04-api-spec.yaml; FastAPI's egne docs-/schema-routes eksponeres ikke.
    app = FastAPI(
        title="Risk Management MVP API",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.readiness_service = ReadinessService(
        partial(ping, engine, settings.readiness_timeout_seconds) if engine is not None else None
    )
    app.state.token_validator = build_token_validator(settings)
    app.state.identity_service = IdentityService(resolver_engine)
    contexts = TenantContextFactory(create_session_factory(engine) if engine is not None else None)
    app.state.tenant_service = TenantService(contexts)
    app.state.tenant_member_service = TenantMemberService(contexts)
    app.state.unit_service = UnitService(contexts)
    app.state.unit_member_service = UnitMemberService(contexts)
    app.state.objective_service = CatalogService(contexts, CatalogKind.OBJECTIVE)
    app.state.category_service = CatalogService(contexts, CatalogKind.CATEGORY)
    app.state.matrix_service = MatrixService(contexts)
    app.state.risk_service = RiskService(contexts)
    app.state.assessment_service = AssessmentService(contexts)
    app.state.risk_link_service = RiskLinkService(contexts)
    app.state.action_service = ActionService(contexts)
    app.state.follow_up_service = FollowUpService(contexts)
    app.state.document_link_service = DocumentLinkService(contexts)
    app.state.dashboard_service = DashboardService(contexts)
    app.state.audit_log_service = AuditLogService(contexts)
    app.state.import_service = ImportService(
        contexts,
        ImportLimits(
            upload=UploadLimits(
                max_bytes=settings.import_max_bytes,
                max_uncompressed_bytes=settings.import_max_uncompressed_bytes,
                max_compression_ratio=settings.import_max_compression_ratio,
            ),
            max_risks=settings.import_max_risks,
            max_actions=settings.import_max_actions,
        ),
    )
    app.state.report_service = ReportService(
        contexts,
        ReportLimits(
            max_risks=settings.report_max_risks,
            render_timeout_seconds=settings.report_render_timeout_seconds,
        ),
    )
    install_problem_handlers(app)
    # Sidst tilføjet = yderst: korrelation omslutter måling, som omslutter fejlhåndtering, så
    # også 500-svar får varighed og korrelations-ID (F8-12).
    app.add_middleware(UnhandledErrorMiddleware)
    app.add_middleware(RequestTimingMiddleware)
    app.add_middleware(CorrelationIdMiddleware)
    app.include_router(api_router)
    return app


app = create_app()
