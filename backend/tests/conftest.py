from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient

from app.application.health import ReadinessService
from app.core.config import Settings
from app.main import create_app

SPEC_PATH = Path(__file__).resolve().parents[2] / "docs" / "04-api-spec.yaml"


@pytest.fixture(scope="session")
def openapi_spec() -> dict[str, Any]:
    with SPEC_PATH.open(encoding="utf-8") as fh:
        spec: dict[str, Any] = yaml.safe_load(fh)
    return spec


async def _ok() -> None:
    return None


@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app(Settings(database_url=None))
    app.state.readiness_service = ReadinessService(_ok)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def unready_client() -> Iterator[TestClient]:
    with TestClient(create_app(Settings(database_url=None))) as test_client:
        yield test_client
