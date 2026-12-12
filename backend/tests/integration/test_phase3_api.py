"""Fase 3 end-to-end mod PostgreSQL: getMe, updateMyPreferences, getTenant, updateTenant.

Appen kører med runtime-rollen (risk_app) og resolver-rollen (risk_identity_resolver) som i
drift; kun Entras JWKS er erstattet af en lokal testnøgle. Dækker 07 F-001 (GET /me med
0/1/flere tenants, deaktiverede brugere, forfalskede identiteter), Gate C (svar valideret mod
04), Gate E (cross-tenant via header, path og UUID'er) og ADR-0001 (CAS, 412, samtidighed).
"""

import asyncio
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from openapi_schema_validator import OAS30Validator
from pydantic import SecretStr
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT4
from sqlalchemy import text, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.api.v1.router import API_PREFIX
from app.core.config import Settings
from app.infrastructure.db.enums import TenantRole, TenantStatus, UserStatus
from app.infrastructure.db.models import Tenant, TenantUserRole, User
from app.infrastructure.db.tenant_session import tenant_transaction
from app.main import create_app
from tests.integration.conftest import MigratedDatabase
from tests.integration.factories import SeededTenant, create_tenant
from tests.tokens import bearer, make_validator

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

Factory = async_sessionmaker[AsyncSession]
SPEC_URI = "urn:risk:openapi"


@pytest.fixture
async def api(test_database: MigratedDatabase) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(
        Settings(
            database_url=SecretStr(test_database.app_url),
            identity_resolver_database_url=SecretStr(test_database.resolver_url),
        )
    )
    app.state.token_validator = make_validator()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    tenant_factory = app.state.tenant_service._contexts._session_factory
    await tenant_factory.kw["bind"].dispose()
    await app.state.identity_service._engine.dispose()


def _validate(spec: dict[str, Any], path: str, method: str, response: httpx.Response) -> None:
    """Statuskoden er deklareret for operationen, og body matcher dens schema."""
    declared = spec["paths"][path][method]["responses"]
    assert str(response.status_code) in declared, (path, method, response.status_code)
    entry = declared[str(response.status_code)]
    if "$ref" in entry:
        entry = spec["components"]["responses"][entry["$ref"].rsplit("/", 1)[1]]
    content = entry["content"]
    media = response.headers["content-type"].split(";")[0]
    schema = content[media]["schema"]
    registry: Registry[Any] = Registry().with_resource(
        SPEC_URI, Resource.from_contents(spec, default_specification=DRAFT4)
    )
    ref = schema.get("$ref")
    OAS30Validator({"$ref": f"{SPEC_URI}{ref}"} if ref else schema, registry=registry).validate(
        response.json()
    )


async def _add_profile(
    factory: Factory,
    tenant: SeededTenant,
    tid: uuid.UUID,
    oid: uuid.UUID,
    *,
    admin: bool = False,
    name: str = "Person",
) -> uuid.UUID:
    async with tenant_transaction(factory, tenant.scope) as tx:
        user = User(
            tenant_id=tenant.scope.tenant_id,
            entra_tenant_id=tid,
            entra_object_id=oid,
            display_name=name,
            email=f"{name.lower()}@example.test",
        )
        tx.session.add(user)
        await tx.session.flush()
        if admin:
            tx.session.add(
                TenantUserRole(
                    tenant_id=tenant.scope.tenant_id, user_id=user.id, role=TenantRole.TENANT_ADMIN
                )
            )
        return user.id


async def _deactivate(factory: Factory, tenant: SeededTenant, user_id: uuid.UUID) -> None:
    async with tenant_transaction(factory, tenant.scope) as tx:
        await tx.session.execute(
            update(User)
            .where(User.id == user_id)
            .values(status=UserStatus.DEACTIVATED, deactivated_at=datetime.now(UTC))
        )


def _admin(tenant: SeededTenant) -> dict[str, str]:
    return bearer(tenant.entra_tenant_id, tenant.admin_object_id)


def _tenant_headers(tenant: SeededTenant, auth: dict[str, str], **extra: str) -> dict[str, str]:
    return {**auth, "X-Tenant-ID": str(tenant.scope.tenant_id), **extra}


# --------------------------------------------------------------------------- getMe


async def test_get_me_without_any_profile_is_403_no_active_profile(
    api: httpx.AsyncClient, openapi_spec: dict[str, Any]
) -> None:
    response = await api.get(f"{API_PREFIX}/me", headers=bearer(uuid.uuid4(), uuid.uuid4()))
    assert response.status_code == 403
    assert response.json()["code"] == "NO_ACTIVE_PROFILE"
    _validate(openapi_spec, "/me", "get", response)


async def test_get_me_single_profile(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tenant = await create_tenant(session_factory, name="Solo A/S")
    response = await api.get(f"{API_PREFIX}/me", headers=_admin(tenant))
    assert response.status_code == 200
    _validate(openapi_spec, "/me", "get", response)
    body = response.json()
    assert body["user"] == {
        "id": str(tenant.admin_user_id),
        "displayName": "Admin",
        "email": None,
        "isActive": True,
    }
    assert body["tenants"] == [
        {
            "id": str(tenant.scope.tenant_id),
            "name": "Solo A/S",
            "tenantRole": "TENANT_ADMIN",
            "preferredLanguage": "da",
        }
    ]
    assert body["preferredLanguage"] == "da"


async def test_get_me_multiple_profiles_excludes_inactive_and_uses_primary_profile(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tid, oid = uuid.uuid4(), uuid.uuid4()
    beta = await create_tenant(session_factory, name="Beta")
    alpha = await create_tenant(session_factory, name="Alpha")
    gone = await create_tenant(session_factory, name="Aaa deactivated")
    paused = await create_tenant(session_factory, name="Aaa suspended")
    await _add_profile(session_factory, beta, tid, oid, admin=True, name="Bea")
    alpha_user = await _add_profile(session_factory, alpha, tid, oid, name="Alf")
    await _deactivate(
        session_factory, gone, await _add_profile(session_factory, gone, tid, oid, name="Gone")
    )
    await _add_profile(session_factory, paused, tid, oid, name="Paused")
    async with tenant_transaction(session_factory, paused.scope) as tx:
        await tx.session.execute(
            update(Tenant)
            .where(Tenant.id == paused.scope.tenant_id)
            .values(status=TenantStatus.SUSPENDED)
        )

    response = await api.get(f"{API_PREFIX}/me", headers=bearer(tid, oid))
    assert response.status_code == 200
    _validate(openapi_spec, "/me", "get", response)
    body = response.json()
    assert body["user"]["id"] == str(alpha_user)
    assert body["user"]["displayName"] == "Alf"
    assert [(t["name"], t["tenantRole"]) for t in body["tenants"]] == [
        ("Alpha", "MEMBER"),
        ("Beta", "TENANT_ADMIN"),
    ]


async def test_get_me_with_forged_identity_returns_no_tenants(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    tenant = await create_tenant(session_factory, name="Target")
    # Samme oid fra et andet Entra-tenant (forfalsket/anden identitet) matcher ikke.
    response = await api.get(
        f"{API_PREFIX}/me", headers=bearer(uuid.uuid4(), tenant.admin_object_id)
    )
    assert response.status_code == 403
    assert "Target" not in response.text


# --------------------------------------------------------------------------- preferences


async def test_update_preferences_syncs_all_active_profiles(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tid, oid = uuid.uuid4(), uuid.uuid4()
    first = await create_tenant(session_factory, name="First")
    second = await create_tenant(session_factory, name="Second")
    await _add_profile(session_factory, first, tid, oid)
    await _add_profile(session_factory, second, tid, oid)

    response = await api.patch(
        f"{API_PREFIX}/me/preferences", headers=bearer(tid, oid), json={"preferredLanguage": "en"}
    )
    assert response.status_code == 200
    _validate(openapi_spec, "/me/preferences", "patch", response)
    body = response.json()
    assert body["preferredLanguage"] == "en"
    assert {t["preferredLanguage"] for t in body["tenants"]} == {"en"}

    again = await api.get(f"{API_PREFIX}/me", headers=bearer(tid, oid))
    assert again.json()["preferredLanguage"] == "en"


@pytest.mark.parametrize("body", [{"preferredLanguage": "de"}, {}, {"preferredLanguage": None}])
async def test_update_preferences_validates_language(
    api: httpx.AsyncClient,
    session_factory: Factory,
    openapi_spec: dict[str, Any],
    body: dict[str, Any],
) -> None:
    tenant = await create_tenant(session_factory)
    response = await api.patch(f"{API_PREFIX}/me/preferences", headers=_admin(tenant), json=body)
    assert response.status_code == 422
    _validate(openapi_spec, "/me/preferences", "patch", response)


async def test_update_preferences_without_profile_is_403(
    api: httpx.AsyncClient, openapi_spec: dict[str, Any]
) -> None:
    """F3-05: 403 NO_ACTIVE_PROFILE er deklareret for updateMyPreferences."""
    response = await api.patch(
        f"{API_PREFIX}/me/preferences",
        headers=bearer(uuid.uuid4(), uuid.uuid4()),
        json={"preferredLanguage": "en"},
    )
    assert response.status_code == 403
    assert response.json()["code"] == "NO_ACTIVE_PROFILE"
    _validate(openapi_spec, "/me/preferences", "patch", response)


# --------------------------------------------------------------------------- getTenant


async def test_get_tenant_for_member(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tenant = await create_tenant(session_factory, name="Readable")
    tid, oid = uuid.uuid4(), uuid.uuid4()
    await _add_profile(session_factory, tenant, tid, oid)
    response = await api.get(
        f"{API_PREFIX}/tenants/{tenant.scope.tenant_id}",
        headers=_tenant_headers(tenant, bearer(tid, oid)),
    )
    assert response.status_code == 200
    _validate(openapi_spec, "/tenants/{tenantId}", "get", response)
    body = response.json()
    assert body["name"] == "Readable"
    assert body["isActive"] is True
    assert body["branding"] == {"logoUrl": None, "primaryColor": None}
    assert body["version"] == 1


async def test_cross_tenant_access_is_404_without_data(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    mine = await create_tenant(session_factory, name="Mine Corp", code="SAME1")
    other = await create_tenant(session_factory, name="Other Corp", code="SAME2")
    auth = _admin(mine)
    attempts = [
        # Header peger på fremmed tenant (ingen profil dér); path matcher headeren.
        (other.scope.tenant_id, other.scope.tenant_id),
        # Path peger på fremmed tenant; header er egen (valideret) tenant.
        (other.scope.tenant_id, mine.scope.tenant_id),
        # Path er egen tenant; header er fremmed tenant.
        (mine.scope.tenant_id, other.scope.tenant_id),
        # Tilfældige UUID'er.
        (uuid.uuid4(), uuid.uuid4()),
        (uuid.uuid4(), mine.scope.tenant_id),
    ]
    for path_id, header_id in attempts:
        headers = {**auth, "X-Tenant-ID": str(header_id)}
        got = await api.get(f"{API_PREFIX}/tenants/{path_id}", headers=headers)
        assert got.status_code == 404, (path_id, header_id)
        _validate(openapi_spec, "/tenants/{tenantId}", "get", got)
        assert "Other Corp" not in got.text and "Mine Corp" not in got.text

        patched = await api.patch(
            f"{API_PREFIX}/tenants/{path_id}",
            headers={**headers, "If-Match": "1"},
            json={"name": "Hijacked"},
        )
        # 404 – ikke 412 – så versionen af en fremmed tenant ikke kan sonderes.
        assert patched.status_code == 404, (path_id, header_id)
        _validate(openapi_spec, "/tenants/{tenantId}", "patch", patched)

    for tenant, name in ((mine, "Mine Corp"), (other, "Other Corp")):
        own = await api.get(
            f"{API_PREFIX}/tenants/{tenant.scope.tenant_id}",
            headers=_tenant_headers(tenant, _admin(tenant)),
        )
        assert own.json()["name"] == name and own.json()["version"] == 1


async def test_deactivated_profile_and_suspended_tenant_lose_access_immediately(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    tenant = await create_tenant(session_factory)
    tid, oid = uuid.uuid4(), uuid.uuid4()
    user_id = await _add_profile(session_factory, tenant, tid, oid)
    url = f"{API_PREFIX}/tenants/{tenant.scope.tenant_id}"
    headers = _tenant_headers(tenant, bearer(tid, oid))
    assert (await api.get(url, headers=headers)).status_code == 200
    await _deactivate(session_factory, tenant, user_id)
    assert (await api.get(url, headers=headers)).status_code == 404

    admin_headers = _tenant_headers(tenant, _admin(tenant))
    assert (await api.get(url, headers=admin_headers)).status_code == 200
    async with tenant_transaction(session_factory, tenant.scope) as tx:
        await tx.session.execute(
            update(Tenant)
            .where(Tenant.id == tenant.scope.tenant_id)
            .values(status=TenantStatus.SUSPENDED)
        )
    assert (await api.get(url, headers=admin_headers)).status_code == 404


@pytest.mark.parametrize("value", [None, "not-a-uuid"])
async def test_missing_or_malformed_tenant_header_is_validation_error(
    api: httpx.AsyncClient, session_factory: Factory, value: str | None
) -> None:
    """F3-06 (accepteret standardadfærd): påkrævet `format: uuid`-header valideres → 422."""
    tenant = await create_tenant(session_factory)
    headers = _admin(tenant) | ({"X-Tenant-ID": value} if value else {})
    response = await api.get(f"{API_PREFIX}/tenants/{tenant.scope.tenant_id}", headers=headers)
    assert response.status_code == 422


# --------------------------------------------------------------------------- updateTenant


async def _audit_rows(owner_engine: AsyncEngine, tenant: SeededTenant) -> list[Any]:
    async with owner_engine.connect() as conn:
        result = await conn.execute(
            text(
                "SELECT actor_user_id, action_type, object_type, object_id, before_data, "
                "after_data, correlation_id, request_id FROM risk_management.audit_events "
                "WHERE tenant_id = :t ORDER BY id"
            ),
            {"t": tenant.scope.tenant_id},
        )
        return list(result)


async def test_member_cannot_update_tenant(
    api: httpx.AsyncClient,
    session_factory: Factory,
    owner_engine: AsyncEngine,
    openapi_spec: dict[str, Any],
) -> None:
    tenant = await create_tenant(session_factory)
    tid, oid = uuid.uuid4(), uuid.uuid4()
    await _add_profile(session_factory, tenant, tid, oid)
    response = await api.patch(
        f"{API_PREFIX}/tenants/{tenant.scope.tenant_id}",
        headers=_tenant_headers(tenant, bearer(tid, oid), **{"If-Match": "1"}),
        json={"name": "Nope"},
    )
    assert response.status_code == 403
    _validate(openapi_spec, "/tenants/{tenantId}", "patch", response)
    assert await _audit_rows(owner_engine, tenant) == []


async def test_admin_updates_name_and_branding_with_audit(
    api: httpx.AsyncClient,
    session_factory: Factory,
    owner_engine: AsyncEngine,
    openapi_spec: dict[str, Any],
) -> None:
    tenant = await create_tenant(session_factory, name="Before")
    url = f"{API_PREFIX}/tenants/{tenant.scope.tenant_id}"
    correlation = str(uuid.uuid4())
    response = await api.patch(
        url,
        headers=_tenant_headers(
            tenant, _admin(tenant), **{"If-Match": '"1"', "X-Correlation-ID": correlation}
        ),
        json={
            "name": "After",
            "branding": {"logoUrl": "https://cdn.example.test/logo.png", "primaryColor": "#AA0011"},
        },
    )
    assert response.status_code == 200
    _validate(openapi_spec, "/tenants/{tenantId}", "patch", response)
    body = response.json()
    assert body["name"] == "After" and body["version"] == 2
    assert body["branding"] == {
        "logoUrl": "https://cdn.example.test/logo.png",
        "primaryColor": "#AA0011",
    }

    # Kun branding: versionen øges stadig; logo kan ryddes med null; farven bevares.
    branding_only = await api.patch(
        url,
        headers=_tenant_headers(tenant, _admin(tenant), **{"If-Match": "2"}),
        json={"branding": {"logoUrl": None}},
    )
    assert branding_only.status_code == 200
    assert branding_only.json()["version"] == 3
    assert branding_only.json()["branding"] == {"logoUrl": None, "primaryColor": "#AA0011"}

    rows = await _audit_rows(owner_engine, tenant)
    assert len(rows) == 2
    first = rows[0]
    assert first.actor_user_id == tenant.admin_user_id
    assert (first.action_type, first.object_type) == ("tenant.updated", "tenant")
    assert first.object_id == tenant.scope.tenant_id
    assert first.before_data == {
        "name": "Before",
        "branding": {"logoUrl": None, "primaryColor": None},
    }
    assert first.after_data["name"] == "After"
    assert str(first.correlation_id) == correlation and first.request_id == correlation


async def test_stale_version_is_412_without_audit(
    api: httpx.AsyncClient,
    session_factory: Factory,
    owner_engine: AsyncEngine,
    openapi_spec: dict[str, Any],
) -> None:
    tenant = await create_tenant(session_factory, name="Stable")
    response = await api.patch(
        f"{API_PREFIX}/tenants/{tenant.scope.tenant_id}",
        headers=_tenant_headers(tenant, _admin(tenant), **{"If-Match": "7"}),
        json={"name": "Changed"},
    )
    assert response.status_code == 412
    _validate(openapi_spec, "/tenants/{tenantId}", "patch", response)
    assert response.json()["code"] == "PRECONDITION_FAILED"
    assert await _audit_rows(owner_engine, tenant) == []


async def test_concurrent_updates_exactly_one_wins(
    api: httpx.AsyncClient, session_factory: Factory, owner_engine: AsyncEngine
) -> None:
    tenant = await create_tenant(session_factory, name="Race")
    url = f"{API_PREFIX}/tenants/{tenant.scope.tenant_id}"
    headers = _tenant_headers(tenant, _admin(tenant), **{"If-Match": "1"})
    responses = await asyncio.gather(
        *(api.patch(url, headers=headers, json={"name": f"Writer {i}"}) for i in range(5))
    )
    statuses = sorted(r.status_code for r in responses)
    assert statuses == [200, 412, 412, 412, 412]
    assert len(await _audit_rows(owner_engine, tenant)) == 1


@pytest.mark.parametrize(
    ("headers", "body", "path"),
    [
        ({"If-Match": "*"}, {"name": "x"}, "header.If-Match"),
        ({"If-Match": 'W/"1"'}, {"name": "x"}, "header.If-Match"),
        ({}, {"name": "x"}, None),
        ({"If-Match": "1"}, {}, "body"),
        ({"If-Match": "1"}, {"name": "   "}, "body.name"),
        ({"If-Match": "1"}, {"name": None}, None),
        ({"If-Match": "1"}, {"name": "x" * 201}, None),
        ({"If-Match": "1"}, {"branding": {"primaryColor": None}}, "body.branding.primaryColor"),
        ({"If-Match": "1"}, {"branding": {"primaryColor": "red"}}, None),
        ({"If-Match": "1"}, {"branding": {"logoUrl": "http://x.test/l.png"}}, None),
        ({"If-Match": "1"}, {"branding": None}, "body.branding"),
    ],
)
async def test_update_tenant_validation_errors(
    api: httpx.AsyncClient,
    session_factory: Factory,
    owner_engine: AsyncEngine,
    openapi_spec: dict[str, Any],
    headers: dict[str, str],
    body: dict[str, Any],
    path: str | None,
) -> None:
    tenant = await create_tenant(session_factory)
    response = await api.patch(
        f"{API_PREFIX}/tenants/{tenant.scope.tenant_id}",
        headers=_tenant_headers(tenant, _admin(tenant), **headers),
        json=body,
    )
    assert response.status_code == 422, response.text
    _validate(openapi_spec, "/tenants/{tenantId}", "patch", response)
    if path is not None:
        assert [e["path"] for e in response.json()["errors"]] == [path]
    assert await _audit_rows(owner_engine, tenant) == []
