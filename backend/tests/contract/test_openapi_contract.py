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
PHASE4_OPERATIONS = {
    "listTenantMembers",
    "createTenantMember",
    "updateTenantMember",
    "listPrograms",
    "createProgram",
    "getProgram",
    "updateProgram",
    "listProjects",
    "createProject",
    "getProject",
    "updateProject",
    "listUnitMembers",
    "createUnitMember",
    "updateUnitMember",
}


PHASE5_OPERATIONS = {
    "listTenantObjectives",
    "createTenantObjective",
    "listUnitObjectives",
    "createUnitObjective",
    "updateObjective",
    "listTenantCategories",
    "createTenantCategory",
    "listUnitCategories",
    "createUnitCategory",
    "updateCategory",
    "getTenantMatrix",
    "createTenantMatrixVersion",
    "getEffectiveUnitMatrix",
    "changeUnitMatrixMode",
}


PHASE6_OPERATIONS = {
    "listOwnedRisks",
    "createRiskDraft",
    "listDeletedRisks",
    "getRisk",
    "updateRisk",
    "softDeleteRisk",
    "activateRisk",
    "changeRiskStatus",
    "closeRisk",
    "reopenRisk",
    "restoreRisk",
    "listRiskAssessments",
    "saveRiskAssessment",
    "getCurrentRiskAssessment",
    "getAssessmentDraft",
    "upsertAssessmentDraft",
    "deleteAssessmentDraft",
}


PHASE7_OPERATIONS = {
    "listLinkedRisks",
    "transferRiskOwnership",
    "listRiskUnitLinks",
    "createRiskUnitLink",
    "deleteRiskUnitLink",
    "listMitigatingActions",
    "createMitigatingAction",
    "updateMitigatingAction",
    "listFollowUpEntries",
    "createFollowUpEntry",
    "listDocumentLinks",
    "createDocumentLink",
    "deleteDocumentLink",
    "getLinkedUnitAssessment",
    "saveLinkedUnitAssessment",
}

PHASE8_OPERATIONS = {
    "getDashboardSummary",
    "getDashboardMatrix",
    "listDashboardActionsDue",
    "listDashboardReviewsDue",
    "listAuditEvents",
}

PHASE9_OPERATIONS = {
    "downloadImportTemplate",
    "previewRiskImport",
    "getImportPreview",
    "confirmRiskImport",
}

PHASE10_OPERATIONS = {"createRiskReport"}

# 06 §6 Fase 11: opsætningsguiden (UX-022), allokeret ved F5-11.
PHASE11_OPERATIONS = {"completeTenantOnboarding"}

# 06 §6 Fase 12: GDPR-anonymisering (UX-018), allokeret ved F4-06.
PHASE12_OPERATIONS = {"anonymizeTenantUser"}

# CLAUDE.md §3: operationer uden If-Match i 04.
NO_IF_MATCH = {"updateMyPreferences", "deleteRiskUnitLink", "deleteDocumentLink"}


def test_implemented_operations_are_exactly_phase_1_to_12() -> None:
    assert (
        set(_implemented_operations().values())
        == PHASE3_OPERATIONS
        | PHASE4_OPERATIONS
        | PHASE5_OPERATIONS
        | PHASE6_OPERATIONS
        | PHASE7_OPERATIONS
        | PHASE8_OPERATIONS
        | PHASE9_OPERATIONS
        | PHASE10_OPERATIONS
        | PHASE11_OPERATIONS
        | PHASE12_OPERATIONS
    )


def test_all_contract_operations_are_implemented(openapi_spec: dict[str, Any]) -> None:
    """06 §14: alle 78 OpenAPI-operationer er implementeret efter Fase 12."""
    declared = {
        op["operationId"]
        for item in openapi_spec["paths"].values()
        for op in item.values()
        if isinstance(op, dict) and "operationId" in op
    }
    assert len(declared) == 78
    assert set(_implemented_operations().values()) == declared


def test_anonymize_tenant_user_declares_conflict(openapi_spec: dict[str, Any]) -> None:
    """CR-2026-12-13-fase12-security-release (F12-01)."""
    responses = openapi_spec["paths"]["/tenants/{tenantId}/users/{userId}/anonymize"]["post"][
        "responses"
    ]
    assert set(responses) == {"200", "401", "403", "404", "409"}


@pytest.mark.parametrize("schema", ["TenantMember", "UnitMember"])
def test_member_schemas_expose_required_version(openapi_spec: dict[str, Any], schema: str) -> None:
    """CR-2026-12-12-fase4-organization (F4-01): version til If-Match."""
    member = openapi_spec["components"]["schemas"][schema]
    assert "version" in member["required"]
    assert member["properties"]["version"]["type"] == "integer"


def test_phase4_to_12_operations_declare_contract_headers(openapi_spec: dict[str, Any]) -> None:
    """POST kræver Idempotency-Key og PATCH/PUT/DELETE If-Match (06 »Kontraktremediering«,
    ADR-0001) – undtagen CLAUDE.md §3-undtagelserne. Livscyklus-POST kræver begge (04)."""
    lifecycle = {
        "activateRisk",
        "changeRiskStatus",
        "closeRisk",
        "reopenRisk",
        "restoreRisk",
        "transferRiskOwnership",
    }
    phases = (
        PHASE4_OPERATIONS
        | PHASE5_OPERATIONS
        | PHASE6_OPERATIONS
        | PHASE7_OPERATIONS
        | PHASE8_OPERATIONS
        | PHASE9_OPERATIONS
        | PHASE10_OPERATIONS
        | PHASE11_OPERATIONS
        | PHASE12_OPERATIONS
    )
    for path, item in openapi_spec["paths"].items():
        for method, operation in item.items():
            operation_id = operation.get("operationId")
            if operation_id not in phases:
                continue
            refs = {p.get("$ref", "").rsplit("/", 1)[-1] for p in operation["parameters"]}
            assert "TenantHeader" in refs, path
            if method == "post":
                assert "IdempotencyKey" in refs, path
            if operation_id in NO_IF_MATCH:
                assert "IfMatch" not in refs, path
            elif method in ("patch", "put", "delete") or operation_id in lifecycle:
                assert "IfMatch" in refs, path


@pytest.mark.parametrize(("path", "method"), [("/me", "get"), ("/me/preferences", "patch")])
def test_identity_operations_declare_403_for_no_active_profile(
    openapi_spec: dict[str, Any], path: str, method: str
) -> None:
    """CR-2026-12-12-fase3-identity (F3-03, F3-05)."""
    responses = openapi_spec["paths"][path][method]["responses"]
    assert responses["403"] == {"$ref": "#/components/responses/Forbidden"}


_TENANT = "00000000-0000-4000-8000-000000000001"
_ID = "00000000-0000-4000-8000-000000000002"
_TH = {"X-Tenant-ID": _TENANT}
_POST = {**_TH, "Idempotency-Key": "key-12345678"}
_PATCH = {**_TH, "If-Match": "1"}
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
    ("GET", f"/tenants/{_TENANT}/members", "get", {"headers": _TH}),
    (
        "POST",
        f"/tenants/{_TENANT}/members",
        "post",
        {"headers": _POST, "json": {"entraObjectId": _ID, "displayName": "x", "role": "MEMBER"}},
    ),
    (
        "PATCH",
        f"/tenants/{_TENANT}/members/{_ID}",
        "patch",
        {"headers": _PATCH, "json": {"isActive": False}},
    ),
    ("GET", "/programs", "get", {"headers": _TH}),
    (
        "POST",
        "/programs",
        "post",
        {"headers": _POST, "json": {"code": "AB", "name": "x", "administratorUserId": _ID}},
    ),
    ("GET", f"/programs/{_ID}", "get", {"headers": _TH}),
    ("PATCH", f"/programs/{_ID}", "patch", {"headers": _PATCH, "json": {"name": "x"}}),
    ("GET", "/projects", "get", {"headers": _TH}),
    (
        "POST",
        "/projects",
        "post",
        {"headers": _POST, "json": {"code": "AB", "name": "x", "administratorUserId": _ID}},
    ),
    ("GET", f"/projects/{_ID}", "get", {"headers": _TH}),
    ("PATCH", f"/projects/{_ID}", "patch", {"headers": _PATCH, "json": {"name": "x"}}),
    ("GET", f"/units/PROJECT/{_ID}/members", "get", {"headers": _TH}),
    (
        "POST",
        f"/units/PROJECT/{_ID}/members",
        "post",
        {"headers": _POST, "json": {"userId": _ID, "role": "USER"}},
    ),
    (
        "PATCH",
        f"/units/PROJECT/{_ID}/members/{_ID}",
        "patch",
        {"headers": _PATCH, "json": {"role": "USER"}},
    ),
    *[
        entry
        for kind in ("risk-objectives", "risk-categories")
        for entry in (
            ("GET", f"/tenants/{_TENANT}/{kind}", "get", {"headers": _TH}),
            (
                "POST",
                f"/tenants/{_TENANT}/{kind}",
                "post",
                {"headers": _POST, "json": {"name": "x"}},
            ),
            ("GET", f"/units/PROJECT/{_ID}/{kind}", "get", {"headers": _TH}),
            (
                "POST",
                f"/units/PROJECT/{_ID}/{kind}",
                "post",
                {"headers": _POST, "json": {"name": "x"}},
            ),
            ("PATCH", f"/{kind}/{_ID}", "patch", {"headers": _PATCH, "json": {"name": "x"}}),
        )
    ],
    ("GET", f"/tenants/{_TENANT}/matrix", "get", {"headers": _TH}),
    ("POST", f"/tenants/{_TENANT}/matrix", "post", {"headers": _POST, "json": {}}),
    ("GET", f"/units/PROGRAM/{_ID}/matrix", "get", {"headers": _TH}),
    (
        "POST",
        f"/units/PROGRAM/{_ID}/matrix",
        "post",
        {"headers": _POST, "json": {"mode": "RETURN_TO_TENANT_DEFAULT"}},
    ),
    # Fase 6
    ("GET", f"/units/PROJECT/{_ID}/risks", "get", {"headers": _TH}),
    (
        "POST",
        f"/units/PROJECT/{_ID}/risks",
        "post",
        {"headers": _POST, "json": {"title": "x", "riskEvent": "y"}},
    ),
    ("GET", f"/units/PROGRAM/{_ID}/trash", "get", {"headers": _TH}),
    ("GET", f"/risks/{_ID}", "get", {"headers": _TH}),
    ("PATCH", f"/risks/{_ID}", "patch", {"headers": _PATCH, "json": {"title": "x"}}),
    ("DELETE", f"/risks/{_ID}", "delete", {"headers": _PATCH, "json": {"reason": "x"}}),
    *[
        ("POST", f"/risks/{_ID}/{action}", "post", {"headers": {**_POST, **_PATCH}, "json": body})
        for action, body in (
            ("activate", None),
            ("status", {"status": "OPEN"}),
            ("close", {"reason": "x"}),
            ("reopen", None),
            ("restore", None),
        )
    ],
    ("GET", f"/risks/{_ID}/assessments", "get", {"headers": _TH}),
    ("POST", f"/risks/{_ID}/assessments", "post", {"headers": _POST, "json": {}}),
    (
        "GET",
        f"/risks/{_ID}/assessments/current?assessmentUnitType=PROJECT&assessmentUnitId={_ID}",
        "get",
        {"headers": _TH},
    ),
    ("GET", f"/risks/{_ID}/assessment-drafts?unitId={_ID}", "get", {"headers": _TH}),
    (
        "PUT",
        f"/risks/{_ID}/assessment-drafts",
        "put",
        {"headers": _PATCH, "json": {"unitId": _ID, "matrixVersionId": _ID}},
    ),
    ("DELETE", f"/risks/{_ID}/assessment-drafts?unitId={_ID}", "delete", {"headers": _PATCH}),
    # Fase 7
    ("GET", f"/units/PROJECT/{_ID}/linked-risks", "get", {"headers": _TH}),
    (
        "POST",
        f"/risks/{_ID}/transfer",
        "post",
        {
            "headers": {**_POST, **_PATCH},
            "json": {
                "newOwnerUnitType": "PROJECT",
                "newOwnerUnitId": _ID,
                "objectiveId": _ID,
                "categoryId": _ID,
            },
        },
    ),
    ("GET", f"/risks/{_ID}/links", "get", {"headers": _TH}),
    (
        "POST",
        f"/risks/{_ID}/links",
        "post",
        {"headers": _POST, "json": {"unitType": "PROJECT", "unitId": _ID}},
    ),
    ("DELETE", f"/risks/{_ID}/links/{_ID}", "delete", {"headers": _TH}),
    ("GET", f"/risks/{_ID}/actions", "get", {"headers": _TH}),
    ("POST", f"/risks/{_ID}/actions", "post", {"headers": _POST, "json": {}}),
    ("PATCH", f"/actions/{_ID}", "patch", {"headers": _PATCH, "json": {"status": "COMPLETED"}}),
    ("GET", f"/risks/{_ID}/follow-up-entries", "get", {"headers": _TH}),
    (
        "POST",
        f"/risks/{_ID}/follow-up-entries",
        "post",
        {"headers": _POST, "json": {"entryType": "COMMENT", "text": "x"}},
    ),
    ("GET", f"/risks/{_ID}/document-links", "get", {"headers": _TH}),
    (
        "POST",
        f"/risks/{_ID}/document-links",
        "post",
        {"headers": _POST, "json": {"title": "x", "url": "https://example.com"}},
    ),
    ("DELETE", f"/risks/{_ID}/document-links/{_ID}", "delete", {"headers": _TH}),
    ("GET", f"/units/PROJECT/{_ID}/linked-risks/{_ID}/assessment", "get", {"headers": _TH}),
    ("POST", f"/units/PROJECT/{_ID}/linked-risks/{_ID}/assessment", "post", {"headers": _POST}),
    # Fase 8
    ("GET", f"/units/PROJECT/{_ID}/dashboard/summary", "get", {"headers": _TH}),
    ("GET", f"/units/PROJECT/{_ID}/dashboard/matrix?riskType=RESIDUAL", "get", {"headers": _TH}),
    ("GET", f"/units/PROJECT/{_ID}/dashboard/actions-due", "get", {"headers": _TH}),
    ("GET", f"/units/PROJECT/{_ID}/dashboard/reviews-due", "get", {"headers": _TH}),
    ("GET", f"/tenants/{_TENANT}/audit-events", "get", {"headers": _TH}),
    # Fase 9
    ("GET", "/imports/template?language=da", "get", {"headers": _TH}),
    (
        "POST",
        f"/units/PROJECT/{_ID}/imports/preview",
        "post",
        {"headers": _POST, "files": {"file": ("risks.xlsx", b"PK", "application/octet-stream")}},
    ),
    ("GET", f"/imports/batches/{_ID}", "get", {"headers": _TH}),
    (
        "POST",
        f"/imports/batches/{_ID}/confirm",
        "post",
        {
            "headers": _POST,
            "json": {
                "acceptDuplicate": False,
                "objectiveResolutions": [],
                "categoryResolutions": [],
            },
        },
    ),
    # Fase 10
    (
        "POST",
        f"/units/PROJECT/{_ID}/reports",
        "post",
        {"headers": _POST, "json": {"format": "PDF", "language": "da"}},
    ),
    # Fase 11
    (
        "POST",
        f"/tenants/{_TENANT}/onboarding/complete",
        "post",
        {"headers": _POST, "json": {"skipped": False}},
    ),
]


def _spec_path(path: str, spec: dict[str, Any]) -> str:
    """Konkret sti → path-template i 04."""
    parts = path.split("?", 1)[0].strip("/").split("/")
    for template in spec["paths"]:
        tparts = template.strip("/").split("/")
        if len(tparts) == len(parts) and all(
            t.startswith("{") or t == p for t, p in zip(tparts, parts, strict=True)
        ):
            return template
    raise AssertionError(path)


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
        method,
        f"{API_PREFIX}{path}",
        headers=headers,
        json=kwargs.get("json"),
        files=kwargs.get("files"),
    )
    spec_path = _spec_path(path, openapi_spec)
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
