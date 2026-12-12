import json
import logging
import uuid

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.api.v1.router import API_PREFIX
from app.core.config import Settings
from app.main import create_app

LIVE = f"{API_PREFIX}/health/live"


def test_valid_correlation_id_is_echoed(client: TestClient) -> None:
    response = client.get(LIVE, headers={"X-Correlation-ID": "client-req-42"})
    assert response.headers["X-Correlation-ID"] == "client-req-42"


@pytest.mark.parametrize("value", ["a" * 101, "<script>alert(1)</script>", "a b"])
def test_invalid_correlation_id_is_replaced(client: TestClient, value: str) -> None:
    response = client.get(LIVE, headers={"X-Correlation-ID": value})
    echoed = response.headers["X-Correlation-ID"]
    assert echoed != value
    assert uuid.UUID(echoed).version == 4


def test_health_endpoints_require_no_token(client: TestClient) -> None:
    assert client.get(LIVE).status_code == 200
    assert client.get(f"{API_PREFIX}/health/ready").status_code == 200


def test_unhandled_error_does_not_leak_details(caplog: pytest.LogCaptureFixture) -> None:
    app = create_app(Settings(database_url=None))
    secret = "Risk event: confidential merger details"

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError(secret)

    with caplog.at_level(logging.ERROR):
        response = TestClient(app).get("/boom", headers={"X-Correlation-ID": "trace-500"})
    assert response.status_code == 500
    assert response.headers["content-type"] == "application/problem+json"
    assert response.headers["X-Correlation-ID"] == "trace-500"
    body = response.json()
    assert body["code"] == "INTERNAL_ERROR"
    assert body["traceId"] == "trace-500"
    assert secret not in response.text
    assert all(secret not in record.getMessage() for record in caplog.records)
    assert all(secret not in json.dumps(getattr(r, "fields", {})) for r in caplog.records)


def test_database_url_is_not_rendered() -> None:
    settings = Settings(database_url=SecretStr("postgresql+psycopg://u:topsecret@h/db"))
    assert "topsecret" not in repr(settings)
    assert "topsecret" not in str(settings.model_dump())
