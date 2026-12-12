"""FastAPI app-factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import partial

from fastapi import FastAPI

from app.api.problem import UnhandledErrorMiddleware, install_problem_handlers
from app.api.v1.router import api_router
from app.application.health import ReadinessService
from app.core.config import Settings, get_settings
from app.core.correlation import CorrelationIdMiddleware
from app.core.logging import configure_logging
from app.infrastructure.database import create_engine, ping


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    engine = (
        create_engine(settings.database_url.get_secret_value())
        if settings.database_url is not None
        else None
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        if engine is not None:
            await engine.dispose()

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
    install_problem_handlers(app)
    # Sidst tilføjet = yderst: korrelation omslutter fejlhåndtering.
    app.add_middleware(UnhandledErrorMiddleware)
    app.add_middleware(CorrelationIdMiddleware)
    app.include_router(api_router)
    return app


app = create_app()
