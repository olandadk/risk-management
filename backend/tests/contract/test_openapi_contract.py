"""Gate C: implementerede routes og svar matcher docs/04-api-spec.yaml."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from openapi_schema_validator import OAS30Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT4

from app.api.problem import PROBLEM_MEDIA_TYPE
from app.api.v1.router import API_PREFIX
from app.core.config import Settings
from app.main import create_app

SPEC_URI = "urn:risk:openapi"


def _validator(spec: dict[str, Any], schema: dict[str, Any]) -> OAS30Validator:
    registry: Registry[Any] = Registry().with_resource(
        SPEC_URI, Resource.from_contents(spec, default_specification=DRAFT4)
    )
    return OAS30Validator(
        {"$ref": f"{SPEC_URI}{schema['$ref']}"} if "$ref" in schema else schema, registry=registry
    )


def _problem_validator(spec: dict[str, Any]) -> OAS30Validator:
    return _validator(spec, {"$ref": "#/components/schemas/Problem"})


def test_spec_base_path_is_api_v1(openapi_spec: dict[str, Any]) -> None:
    assert any(s["url"].endswith(API_PREFIX) for s in openapi_spec["servers"])


def _implemented_operations() -> dict[tuple[str, str], str]:
    """(metode, path) -> operationId for alle routes, via FastAPI's offentlige openapi()."""
    generated = create_app(Settings(database_url=None)).openapi()
    return {
        (method.upper(), path): operation["operationId"]
        for path, item in generated.get("paths", {}).items()
        for method, operation in item.items()
    }


def test_every_route_exists_in_contract_with_same_operation_id(
    openapi_spec: dict[str, Any],
) -> None:
    implemented = _implemented_operations()
    assert implemented, "ingen routes registreret"
    for (method, path), operation_id in implemented.items():
        assert path.startswith(API_PREFIX), path
        spec_path = path.removeprefix(API_PREFIX)
        assert spec_path in openapi_spec["paths"], f"route uden kontrakt: {path}"
        operation = openapi_spec["paths"][spec_path].get(method.lower())
        assert operation is not None, f"{method} {path} findes ikke i 04"
        assert operation["operationId"] == operation_id


PHASE3_OPERATIONS = {
    "getLiveness",
    "getReadiness",
    "getMe",
    "updateMyPreferences",
    "getTenant",
    "updateTenant",
}


def test_implemented_operations_are_exactly_phase_1_to_3() -> None:
    assert set(_implemented_operations().values()) == PHASE3_OPERATIONS


@pytest.mark.parametrize(("path", "method"), [("/me", "get"), ("/me/preferences", "patch")])
def test_identity_operations_declare_403_for_no_active_profile(
    openapi_spec: dict[str, Any], path: str, method: str
) -> None:
    """CR-2026-12-12-fase3-identity (F3-03, F3-05)."""
    responses = openapi_spec["paths"][path][method]["responses"]
    assert responses["403"] == {"$ref": "#/components/responses/Forbidden"}


_TENANT = "00000000-0000-4000-8000-000000000001"
PROTECTED = [
    ("GET", "/me", "get", {}),
    ("PATCH", "/me/preferences", "patch", {"json": {"preferredLanguage": "en"}}),
    ("GET", f"/tenants/{_TENANT}", "get", {"headers": {"X-Tenant-ID": _TENANT}}),
    (
        "PATCH",
        f"/tenants/{_TENANT}",
        "patch",
        {"headers": {"X-Tenant-ID": _TENANT, "If-Match": "1"}, "json": {"name": "x"}},
    ),
]


@pytest.mark.parametrize(("method", "path", "spec_method", "kwargs"), PROTECTED)
@pytest.mark.parametrize("authorization", [None, "Bearer", "Basic abc", "Bearer not-a-jwt"])
def test_protected_operations_return_declared_401_problem(
    client: TestClient,
    openapi_spec: dict[str, Any],
    method: str,
    path: str,
    spec_method: str,
    kwargs: dict[str, Any],
    authorization: str | None,
) -> None:
    headers = dict(kwargs.get("headers", {}))
    if authorization is not None:
        headers["Authorization"] = authorization
    response = client.request(
        method, f"{API_PREFIX}{path}", headers=headers, json=kwargs.get("json")
    )
    spec_path = "/tenants/{tenantId}" if path.startswith("/tenants/") else path
    assert "401" in openapi_spec["paths"][spec_path][spec_method]["responses"]
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.headers["content-type"] == PROBLEM_MEDIA_TYPE
    _problem_validator(openapi_spec).validate(response.json())
    assert response.json()["code"] == "UNAUTHORIZED"


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json", f"{API_PREFIX}/openapi.json"])
def test_framework_generated_docs_are_not_exposed(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 404


def test_get_liveness_matches_contract(client: TestClient, openapi_spec: dict[str, Any]) -> None:
    response = client.get(f"{API_PREFIX}/health/live")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    schema = openapi_spec["paths"]["/health/live"]["get"]["responses"]["200"]["content"][
        "application/json"
    ]["schema"]
    _validator(openapi_spec, schema).validate(response.json())
    assert response.json() == {"status": "ok"}


def test_get_readiness_ready_matches_contract(
    client: TestClient, openapi_spec: dict[str, Any]
) -> None:
    response = client.get(f"{API_PREFIX}/health/ready")
    declared = openapi_spec["paths"]["/health/ready"]["get"]["responses"]
    assert str(response.status_code) in declared
    assert response.status_code == 200
    assert response.content == b""


def test_get_readiness_unavailable_matches_contract(
    unready_client: TestClient, openapi_spec: dict[str, Any]
) -> None:
    response = unready_client.get(f"{API_PREFIX}/health/ready")
    declared = openapi_spec["paths"]["/health/ready"]["get"]["responses"]
    assert response.status_code == 503
    assert "503" in declared
    assert response.headers["content-type"] == PROBLEM_MEDIA_TYPE
    _problem_validator(openapi_spec).validate(response.json())


@pytest.mark.parametrize(
    ("method", "path", "status"),
    [
        ("GET", f"{API_PREFIX}/does-not-exist", 404),
        ("GET", "/", 404),
        ("POST", f"{API_PREFIX}/health/live", 405),
    ],
)
def test_framework_errors_are_problem_responses(
    client: TestClient, openapi_spec: dict[str, Any], method: str, path: str, status: int
) -> None:
    response = client.request(method, path)
    assert response.status_code == status
    assert response.headers["content-type"] == PROBLEM_MEDIA_TYPE
    body = response.json()
    _problem_validator(openapi_spec).validate(body)
    assert body["status"] == status
    assert body["traceId"] == response.headers["X-Correlation-ID"]


def test_problem_model_required_fields_match_contract(openapi_spec: dict[str, Any]) -> None:
    from app.api.problem import FieldError, Problem

    schemas = openapi_spec["components"]["schemas"]
    problem_fields = {f.alias or name for name, f in Problem.model_fields.items()}
    assert problem_fields == set(schemas["Problem"]["properties"])
    required = {f.alias or name for name, f in Problem.model_fields.items() if f.is_required()} | {
        "type"
    }  # type har default about:blank men serialiseres altid
    assert set(schemas["Problem"]["required"]) <= required
    assert set(FieldError.model_fields) == set(schemas["FieldError"]["properties"])
