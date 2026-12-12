"""Gate E (Fase 3): fail-closed auth og ingen tokens i logs."""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.api.v1.router import API_PREFIX
from app.core.config import Settings
from app.main import create_app
from tests.tokens import make_token, make_validator


def test_missing_auth_configuration_fails_closed() -> None:
    app = create_app(Settings(database_url=None, entra_audience=None))
    assert app.state.token_validator is None
    response = TestClient(app).get(
        f"{API_PREFIX}/me", headers={"Authorization": f"Bearer {make_token()}"}
    )
    assert response.status_code == 401


def test_configured_audience_builds_validator() -> None:
    app = create_app(Settings(database_url=None, entra_audience="api://risk-management"))
    assert app.state.token_validator is not None


@pytest.mark.parametrize(
    "token",
    [
        make_token(aud="api://other"),
        make_token(sign_with_other_key=True),
        make_token(algorithm="HS256"),
    ],
)
def test_rejected_token_is_not_logged(capsys: pytest.CaptureFixture[str], token: str) -> None:
    # configure_logging skriver struktureret JSON til stdout (app.core.logging).
    app = create_app(Settings(database_url=None, log_level="DEBUG"))
    app.state.token_validator = make_validator()
    capsys.readouterr()
    response = TestClient(app).get(f"{API_PREFIX}/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    logged = capsys.readouterr().out
    assert token not in logged
    assert token.split(".")[1] not in logged  # heller ikke payload-delen
    assert "token rejected" in logged


def test_valid_token_without_resolver_database_is_service_error() -> None:
    """Uden identity-resolver-forbindelse fejler getMe lukket (ingen data, ingen 200)."""
    app = create_app(Settings(database_url=None))
    app.state.token_validator = make_validator()
    response = TestClient(app).get(
        f"{API_PREFIX}/me", headers={"Authorization": f"Bearer {make_token(uuid.uuid4())}"}
    )
    assert response.status_code == 500
    assert response.json()["code"] == "INTERNAL_ERROR"
