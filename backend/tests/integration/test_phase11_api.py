"""Fase 11 end-to-end mod PostgreSQL: `completeTenantOnboarding` (UX-022; ONB-002–ONB-004; F11-02).

Dækker Gate C (svar valideret mod 04, idempotens), Gate E (rolle og cross-tenant) og audit i
samme transaktion. Guidens øvrige trin bruger Fase 3/5-operationer, som er testet dér.
"""

import uuid
from datetime import datetime
from typing import Any

import httpx
import pytest
from sqlalchemy import select

from app.infrastructure.db.models import AuditEvent, Tenant
from app.infrastructure.db.tenant_session import tenant_transaction
from tests.integration.factories import SeededTenant, create_tenant
from tests.integration.test_phase4_api import (
    Factory,
    V,
    _create_member,
    _tid,
    _validate,
    admin_of,
)

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

PATH = "/tenants/{tenantId}/onboarding/complete"


def _url(tenant: SeededTenant) -> str:
    return f"{V}/tenants/{_tid(tenant)}/onboarding/complete"


async def _completed_at(factory: Factory, tenant: SeededTenant) -> datetime | None:
    async with tenant_transaction(factory, tenant.scope) as tx:
        return await tx.session.scalar(
            select(Tenant.onboarding_completed_at).where(Tenant.id == tenant.scope.tenant_id)
        )


async def _audit(factory: Factory, tenant: SeededTenant) -> list[tuple[str, Any]]:
    async with tenant_transaction(factory, tenant.scope) as tx:
        rows = await tx.session.execute(
            select(AuditEvent.action_type, AuditEvent.after_data)
            .where(AuditEvent.action_type.like("tenant.onboarding_%"))
            .order_by(AuditEvent.occurred_at, AuditEvent.id)
        )
        return [(r[0], r[1]) for r in rows]


async def test_admin_completes_onboarding_and_it_is_audited(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    assert await _completed_at(session_factory, tenant) is None
    before = (await api.get(f"{V}/tenants/{_tid(tenant)}", headers=admin.headers())).json()
    # F11-01: getTenant eksponerer status (null før guiden er afsluttet/sprunget over).
    assert before["onboardingCompletedAt"] is None

    response = await api.post(_url(tenant), headers=admin.post(), json={"skipped": False})

    assert response.status_code == 200, response.text
    _validate(openapi_spec, PATH, "post", response)
    assert response.json() == {"success": True}
    assert await _completed_at(session_factory, tenant) is not None
    assert await _audit(session_factory, tenant) == [
        ("tenant.onboarding_completed", {"skipped": False})
    ]
    # tenants.row_version øges af triggeren, så klientens If-Match-cache skal opdateres.
    after = (await api.get(f"{V}/tenants/{_tid(tenant)}", headers=admin.headers())).json()
    assert after["version"] == before["version"] + 1
    _validate(openapi_spec, "/tenants/{tenantId}", "get", httpx.Response(200, json=after))
    stored = await _completed_at(session_factory, tenant)
    assert stored is not None
    assert datetime.fromisoformat(after["onboardingCompletedAt"]) == stored


async def test_skip_and_reopen_record_latest_time(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    """ONB-003/ONB-004, UX-A40: spring over, genåbn og afslut senere."""
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)

    skipped = await api.post(_url(tenant), headers=admin.post(), json={"skipped": True})
    assert skipped.status_code == 200, skipped.text
    first = await _completed_at(session_factory, tenant)
    completed = await api.post(_url(tenant), headers=admin.post(), json={"skipped": False})
    assert completed.status_code == 200, completed.text
    second = await _completed_at(session_factory, tenant)

    assert first is not None and second is not None and second > first
    assert [a for a, _ in await _audit(session_factory, tenant)] == [
        "tenant.onboarding_skipped",
        "tenant.onboarding_completed",
    ]


async def test_member_is_forbidden_without_side_effects(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    """CR-2026-12-03: kun virksomhedsadministrator."""
    tenant = await create_tenant(session_factory)
    member, _ = await _create_member(api, admin_of(tenant))

    response = await api.post(_url(tenant), headers=member.post(), json={"skipped": True})

    assert response.status_code == 403, response.text
    _validate(openapi_spec, PATH, "post", response)
    assert await _completed_at(session_factory, tenant) is None
    assert await _audit(session_factory, tenant) == []


async def test_foreign_tenant_is_not_found(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    """Gate E: path-tenant ≠ valgt tenant → 404; header for fremmed tenant afvises også."""
    own = await create_tenant(session_factory)
    other = await create_tenant(session_factory)
    admin = admin_of(own)

    via_path = await api.post(_url(other), headers=admin.post(), json={"skipped": False})
    assert via_path.status_code == 404, via_path.text
    _validate(openapi_spec, PATH, "post", via_path)

    via_header = await api.post(
        _url(other),
        headers=admin.headers(other.scope.tenant_id, **{"Idempotency-Key": f"key-{uuid.uuid4()}"}),
        json={"skipped": False},
    )
    assert via_header.status_code in (403, 404), via_header.text
    assert await _completed_at(session_factory, other) is None
    assert await _completed_at(session_factory, own) is None


@pytest.mark.parametrize(
    ("headers_without_key", "body"),
    [
        (True, {"skipped": False}),
        (False, {}),
        (False, {"skipped": "yes"}),
        (False, {"skipped": None}),
    ],
)
async def test_invalid_requests_are_rejected(
    api: httpx.AsyncClient,
    session_factory: Factory,
    headers_without_key: bool,
    body: dict[str, Any],
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    headers = admin.headers() if headers_without_key else admin.post()

    response = await api.post(_url(tenant), headers=headers, json=body)

    assert response.status_code == 422, response.text
    assert await _completed_at(session_factory, tenant) is None


async def test_idempotent_replay_and_key_reuse(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    key = f"onboarding-{uuid.uuid4()}"

    first = await api.post(_url(tenant), headers=admin.post(key), json={"skipped": False})
    replay = await api.post(_url(tenant), headers=admin.post(key), json={"skipped": False})
    reused = await api.post(_url(tenant), headers=admin.post(key), json={"skipped": True})

    assert first.status_code == replay.status_code == 200
    assert replay.json() == first.json()
    assert reused.status_code == 409, reused.text
    assert len(await _audit(session_factory, tenant)) == 1
