"""Gate E (Fase 12): sikkerhedsheaders, CORS-allowlist, rate limits, konfiguration og telemetri.

03 »CSP, HSTS, CORS allowlist, rate limits, secrets management … redacted logs«;
CR-2026-12-13-fase12-security-release (F12-05, F12-06).
"""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.problem import PROBLEM_CODES
from app.api.v1.router import API_PREFIX
from app.core.config import Settings
from app.core.rate_limit import ConcurrencyLimiter, SlidingWindowLimiter
from app.core.security_headers import API_CSP
from app.core.telemetry import redact_server_span
from app.main import create_app
from tests.tokens import bearer, make_validator

V = API_PREFIX
TENANT = str(uuid.uuid4())


def _client(**settings: Any) -> TestClient:
    app = create_app(Settings(database_url=None, **settings))
    app.state.token_validator = make_validator()
    return TestClient(app, raise_server_exceptions=False)


def _auth(**extra: str) -> dict[str, str]:
    return {**bearer(uuid.uuid4(), uuid.uuid4()), "X-Tenant-ID": TENANT, **extra}


# --------------------------------------------------------------------------- headers


@pytest.mark.parametrize(
    ("method", "path", "status"),
    [
        ("get", "/health/live", 200),
        ("get", "/me", 401),
        ("get", "/does-not-exist", 404),
    ],
)
def test_security_headers_on_every_response(method: str, path: str, status: int) -> None:
    response = getattr(_client(), method)(f"{V}{path}")
    assert response.status_code == status
    headers = response.headers
    assert headers["content-security-policy"] == API_CSP
    assert "frame-ancestors 'none'" in API_CSP and "default-src 'none'" in API_CSP
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-frame-options"] == "DENY"
    assert headers["referrer-policy"] == "no-referrer"
    assert headers["cache-control"] == "no-store"
    assert headers["strict-transport-security"] == "max-age=31536000; includeSubDomains"


def test_hsts_can_be_disabled_locally() -> None:
    response = _client(hsts_max_age_seconds=0).get(f"{V}/health/live")
    assert "strict-transport-security" not in response.headers


# --------------------------------------------------------------------------- CORS


def test_no_cors_headers_without_allowlist() -> None:
    response = _client().get(f"{V}/health/live", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in response.headers


def test_cors_allowlist_allows_only_listed_origins() -> None:
    client = _client(cors_allowed_origins=["https://risk.example"])
    preflight = client.options(
        f"{V}/me",
        headers={
            "Origin": "https://risk.example",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization,x-tenant-id",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == "https://risk.example"
    assert "access-control-allow-credentials" not in preflight.headers
    assert preflight.headers["content-security-policy"] == API_CSP

    denied = client.options(
        f"{V}/me",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert denied.headers.get("access-control-allow-origin") is None
    simple = client.get(f"{V}/health/live", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in simple.headers


# --------------------------------------------------------------------------- rate limits


def test_sliding_window_limiter_with_retry_after() -> None:
    now = [100.0]
    limiter = SlidingWindowLimiter(2, 60, clock=lambda: now[0])
    assert limiter.hit("a").allowed and limiter.hit("a").allowed
    rejected = limiter.hit("a")
    assert not rejected.allowed and rejected.retry_after_seconds == 60
    assert limiter.hit("b").allowed  # pr. nøgle
    now[0] += 30
    assert limiter.hit("a").retry_after_seconds == 30
    now[0] += 30.1
    assert limiter.hit("a").allowed


def test_sliding_window_limiter_bounds_memory() -> None:
    now = [0.0]
    limiter = SlidingWindowLimiter(1, 1, clock=lambda: now[0], max_keys=3)
    for key in range(3):
        limiter.hit(key)
    now[0] = 5
    limiter.hit("new")
    assert len(limiter._events) == 1


def test_concurrency_limiter() -> None:
    limiter = ConcurrencyLimiter(1)
    assert limiter.try_acquire() and not limiter.try_acquire()
    limiter.release()
    assert limiter.try_acquire()


def _report(client: TestClient, headers: dict[str, str]) -> Any:
    return client.post(
        f"{V}/units/PROJECT/{uuid.uuid4()}/reports",
        headers={**headers, "Idempotency-Key": f"key-{uuid.uuid4()}"},
        json={"format": "PDF", "language": "da"},
    )


def test_report_rate_limit_returns_429_problem(openapi_spec: dict[str, Any]) -> None:
    client = _client(rate_limit_report_per_minute=1)
    headers = _auth()
    first = _report(client, headers)
    assert first.status_code != 429
    second = _report(client, headers)
    assert second.status_code == 429
    assert second.headers["content-type"].startswith("application/problem+json")
    assert int(second.headers["retry-after"]) >= 1
    assert second.json()["code"] == PROBLEM_CODES[429] == "RATE_LIMITED"
    declared = openapi_spec["paths"]["/units/{unitType}/{unitId}/reports"]["post"]["responses"]
    assert "429" in declared
    # Nøglen er identiteten: en anden bruger rammes ikke.
    assert _report(client, _auth()).status_code != 429
    # Samtidighedsloftet frigives efter hvert kald.
    assert client.app.state.rate_limits.report_concurrency.active == 0  # type: ignore[attr-defined]


def test_report_concurrency_cap_returns_429() -> None:
    client = _client()
    limiter = client.app.state.rate_limits.report_concurrency  # type: ignore[attr-defined]
    for _ in range(2):
        assert limiter.try_acquire()
    response = _report(client, _auth())
    assert response.status_code == 429
    assert response.headers["retry-after"] == "5"


@pytest.mark.parametrize(
    ("path", "kwargs"),
    [
        (
            "/units/PROJECT/{id}/imports/preview",
            {"files": {"file": ("x.xlsx", b"PK", "application/octet-stream")}},
        ),
        ("/imports/batches/{id}/confirm", {"json": {"acceptDuplicate": False}}),
    ],
)
def test_import_operations_are_rate_limited(path: str, kwargs: dict[str, Any]) -> None:
    client = _client(rate_limit_import_per_minute=1)
    headers = _auth()
    url = f"{V}{path.format(id=uuid.uuid4())}"
    statuses = [
        client.post(url, headers={**headers, "Idempotency-Key": f"k-{uuid.uuid4()}"}, **kwargs)
        for _ in range(2)
    ]
    assert statuses[0].status_code != 429
    assert statuses[1].status_code == 429


def test_only_operations_declaring_429_are_rate_limited(openapi_spec: dict[str, Any]) -> None:
    declared = {
        op["operationId"]
        for item in openapi_spec["paths"].values()
        for op in item.values()
        if isinstance(op, dict) and "429" in op.get("responses", {})
    }
    assert declared == {"previewRiskImport", "confirmRiskImport", "createRiskReport"}
    client = _client(rate_limit_import_per_minute=1, rate_limit_report_per_minute=1)
    headers = _auth()
    for _ in range(5):
        assert client.get(f"{V}/tenants/{TENANT}", headers=headers).status_code != 429


# --------------------------------------------------------------------------- konfiguration


def _prod(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "environment": "prod",
        "entra_audience": "api://risk-management",
        "database_url": "postgresql+psycopg://app:pw@db/risk",
        "identity_resolver_database_url": "postgresql+psycopg://res:pw@db/risk",
    }
    values.update(overrides)
    return Settings(**values)


def test_prod_configuration_is_accepted_when_complete() -> None:
    assert _prod(cors_allowed_origins=["https://risk.example"]).environment == "prod"


@pytest.mark.parametrize(
    "overrides",
    [
        {"entra_audience": None},
        {"database_url": None},
        {"identity_resolver_database_url": None},
        {"cors_allowed_origins": ["*"]},
        {"cors_allowed_origins": ["http://risk.example"]},
        {"hsts_max_age_seconds": 0},
    ],
)
def test_incomplete_or_unsafe_prod_configuration_fails_fast(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError) as excinfo:
        _prod(**overrides)
    assert "pw@" not in str(excinfo.value)  # ingen secrets i fejlbeskeden


def test_local_configuration_stays_permissive() -> None:
    assert Settings(environment="local", database_url=None).entra_audience is None


# --------------------------------------------------------------------------- telemetri


class _Span:
    def __init__(self, attributes: dict[str, Any]) -> None:
        self.attributes = dict(attributes)

    def is_recording(self) -> bool:
        return True

    def set_attribute(self, key: str, value: Any) -> None:
        self.attributes[key] = value


def test_telemetry_removes_query_strings_from_spans() -> None:
    span = _Span(
        {
            "http.target": "/api/v1/units/PROJECT/x/risks?q=hemmelig+risiko",
            "http.url": "https://api/api/v1/units/PROJECT/x/risks?q=hemmelig+risiko",
            "url.query": "q=hemmelig+risiko",
            "http.method": "GET",
        }
    )
    redact_server_span(span, {"path": "/api/v1/units/PROJECT/x/risks"})
    assert "hemmelig" not in str(span.attributes)
    assert span.attributes["http.target"] == "/api/v1/units/PROJECT/x/risks"
    assert span.attributes["http.url"] == "https://api/api/v1/units/PROJECT/x/risks"


def test_telemetry_is_disabled_without_connection_string() -> None:
    from opentelemetry import trace

    create_app(Settings(database_url=None))
    assert type(trace.get_tracer_provider()).__name__ == "ProxyTracerProvider"
