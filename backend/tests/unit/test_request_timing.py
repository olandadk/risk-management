"""F8-12: varighed pr. request logges med rute-template, aldrig konkrete ID'er."""

import logging
import uuid

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

from app.core.correlation import CorrelationIdMiddleware
from app.core.request_timing import UNMATCHED_ROUTE, RequestTimingMiddleware


def _app() -> FastAPI:
    app = FastAPI()

    @app.get("/units/{unitId}/dashboard/summary")
    async def summary(unitId: str) -> dict[str, str]:  # noqa: N803
        return {"ok": unitId}

    app.add_middleware(RequestTimingMiddleware)
    app.add_middleware(CorrelationIdMiddleware)
    return app


def _records(caplog: pytest.LogCaptureFixture) -> list[dict[str, object]]:
    return [
        getattr(r, "fields", {}) for r in caplog.records if r.getMessage() == "request completed"
    ]


def test_logs_template_status_duration_and_correlation(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="app.request")
    unit_id = str(uuid.uuid4())
    response = TestClient(_app()).get(
        f"/units/{unit_id}/dashboard/summary", headers={"X-Correlation-ID": "trace-1"}
    )
    assert response.status_code == 200
    (fields,) = _records(caplog)
    assert fields["route"] == "/units/{unitId}/dashboard/summary"
    assert fields["method"] == "GET"
    assert fields["status"] == 200
    assert fields["correlationId"] == "trace-1"
    assert isinstance(fields["durationMs"], float)
    assert unit_id not in str(fields)


def test_unmatched_route_is_not_logged_verbatim(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="app.request")
    TestClient(_app()).get("/secret/path/123")
    (fields,) = _records(caplog)
    assert fields["route"] == UNMATCHED_ROUTE
    assert fields["status"] == 404


def test_included_routers_resolve_full_template(caplog: pytest.LogCaptureFixture) -> None:
    """Regression: FastAPI bevarer inkluderede routere indlejret (som `api_router` i main)."""
    inner = APIRouter()

    @inner.get("/units/{unitType}/{unitId}/dashboard/matrix")
    async def matrix(unitType: str, unitId: str) -> dict[str, str]:  # noqa: N803
        return {"ok": unitId}

    api = APIRouter(prefix="/api/v1")
    api.include_router(inner)
    app = FastAPI()
    app.include_router(api)
    app.add_middleware(RequestTimingMiddleware)
    app.add_middleware(CorrelationIdMiddleware)

    caplog.set_level(logging.INFO, logger="app.request")
    unit_id = str(uuid.uuid4())
    TestClient(app).get(f"/api/v1/units/PROJECT/{unit_id}/dashboard/matrix?riskType=TARGET")
    (fields,) = _records(caplog)
    assert fields["route"] == "/api/v1/units/{unitType}/{unitId}/dashboard/matrix"
    assert unit_id not in str(fields) and "TARGET" not in str(fields)


def test_real_app_logs_templates_not_unmatched() -> None:
    """Regression mod `create_app` (der selv konfigurerer logging, så caplog ikke bruges)."""
    from app.core.config import Settings
    from app.main import create_app

    app = create_app(Settings())
    records: list[logging.LogRecord] = []
    handler = logging.Handler()
    handler.emit = records.append  # type: ignore[method-assign]
    logger = logging.getLogger("app.request")
    logger.addHandler(handler)
    try:
        TestClient(app).get("/api/v1/health/live")
        TestClient(app).get(f"/api/v1/units/PROJECT/{uuid.uuid4()}/dashboard/summary")
    finally:
        logger.removeHandler(handler)
    routes = [getattr(r, "fields", {})["route"] for r in records]
    assert routes == [
        "/api/v1/health/live",
        "/api/v1/units/{unitType}/{unitId}/dashboard/summary",
    ]
