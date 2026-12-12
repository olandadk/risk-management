import asyncio
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.api.problem import (
    PROBLEM_MEDIA_TYPE,
    ProblemError,
    build_problem,
    code_for_status,
    install_problem_handlers,
)
from app.application.health import ReadinessService
from app.core.correlation import CorrelationIdMiddleware


def test_codes_follow_contract_response_names() -> None:
    assert code_for_status(400) == "BAD_REQUEST"
    assert code_for_status(401) == "UNAUTHORIZED"
    assert code_for_status(403) == "FORBIDDEN"
    assert code_for_status(404) == "NOT_FOUND"
    assert code_for_status(409) == "CONFLICT"
    assert code_for_status(412) == "PRECONDITION_FAILED"
    assert code_for_status(422) == "VALIDATION_FAILED"
    assert code_for_status(429) == "RATE_LIMITED"


def test_build_problem_serialises_camel_case_and_omits_empty() -> None:
    body = build_problem(404).model_dump(by_alias=True, exclude_none=True)
    assert body["type"] == "about:blank"
    assert body["title"] == "Not Found"
    assert body["status"] == 404
    assert body["code"] == "NOT_FOUND"
    assert "traceId" in body
    assert "detail" not in body and "errors" not in body


def _app() -> FastAPI:
    app = FastAPI()
    install_problem_handlers(app)
    app.add_middleware(CorrelationIdMiddleware)

    class Body(BaseModel):
        title: str

    @app.post("/items")
    async def create(body: Body) -> dict[str, Any]:
        return {"title": body.title}

    @app.get("/conflict")
    async def conflict() -> None:
        raise ProblemError(409, detail="Version conflict.")

    return app


def test_validation_error_maps_to_422_with_field_errors() -> None:
    response = TestClient(_app()).post("/items", json={"title": 123, "secret": "x"})
    assert response.status_code == 422
    assert response.headers["content-type"] == PROBLEM_MEDIA_TYPE
    body = response.json()
    assert body["code"] == "VALIDATION_FAILED"
    assert body["errors"][0]["path"] == "body.title"
    assert "123" not in response.text  # indsendte værdier ekkoes ikke


def test_problem_error_keeps_detail_and_code() -> None:
    body = TestClient(_app()).get("/conflict").json()
    assert body == {
        "type": "about:blank",
        "title": "Conflict",
        "status": 409,
        "detail": "Version conflict.",
        "code": "CONFLICT",
        "traceId": body["traceId"],
    }


def test_readiness_false_when_database_not_configured() -> None:
    assert asyncio.run(ReadinessService(None).is_ready()) is False


def test_readiness_false_when_ping_fails() -> None:
    async def failing() -> None:
        raise ConnectionError("password=hunter2 host=db")

    assert asyncio.run(ReadinessService(failing).is_ready()) is False


@pytest.mark.parametrize("status", [500, 503])
def test_server_codes(status: int) -> None:
    assert code_for_status(status) in {"INTERNAL_ERROR", "SERVICE_UNAVAILABLE"}
