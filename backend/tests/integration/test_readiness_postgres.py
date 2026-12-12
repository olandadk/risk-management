"""Readiness mod rigtig PostgreSQL. Kræver RISK_TEST_DATABASE_URL (docker compose up postgres)."""

import os

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.api.v1.router import API_PREFIX
from app.core.config import Settings
from app.main import create_app

pytestmark = pytest.mark.integration

DATABASE_URL = os.environ.get("RISK_TEST_DATABASE_URL")
requires_db = pytest.mark.skipif(not DATABASE_URL, reason="RISK_TEST_DATABASE_URL er ikke sat")


@requires_db
def test_ready_when_postgres_is_reachable() -> None:
    assert DATABASE_URL is not None
    app = create_app(Settings(database_url=SecretStr(DATABASE_URL)))
    with TestClient(app) as client:
        assert client.get(f"{API_PREFIX}/health/ready").status_code == 200


def test_not_ready_when_postgres_is_unreachable() -> None:
    url = "postgresql+psycopg://nobody:wrong@127.0.0.1:1/none"
    app = create_app(Settings(database_url=SecretStr(url), readiness_timeout_seconds=1.0))
    with TestClient(app) as client:
        response = client.get(f"{API_PREFIX}/health/ready")
    assert response.status_code == 503
    assert response.json()["code"] == "SERVICE_UNAVAILABLE"
    assert "wrong" not in response.text
