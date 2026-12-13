"""F8-12: varighed pr. request logges med rute-template, aldrig konkrete ID'er."""

import logging
import uuid

import pytest
from fastapi import FastAPI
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
