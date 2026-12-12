"""Fase 4 end-to-end mod PostgreSQL: tenantmedlemmer, programmer, projekter, enhedsmedlemmer.

Appen kører med runtime-rollen (risk_app) som i drift. Dækker 06 §6 Fase 4 (regler og
exit-kriterier), CR-2026-12-12-fase4-organization (F4-01, F4-03, F4-05, F4-07), F4-08
(idempotency), Gate C (svar valideret mod 04), Gate E (cross-tenant) og ADR-0001 (CAS/412).
"""

import asyncio
import uuid
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
from openapi_schema_validator import OAS30Validator
from pydantic import SecretStr
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT4
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.v1.router import API_PREFIX
from app.core.config import Settings
from app.infrastructure.db.models import AuditEvent, OrganizationalUnit, Tenant, User
from app.infrastructure.db.tenant_session import tenant_transaction
from app.main import create_app
from tests.integration.conftest import MigratedDatabase
from tests.integration.factories import SeededTenant, create_tenant
from tests.tokens import bearer, make_validator

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

Factory = async_sessionmaker[AsyncSession]
SPEC_URI = "urn:risk:openapi"
V = API_PREFIX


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
    await app.state.tenant_service._contexts._session_factory.kw["bind"].dispose()
    await app.state.identity_service._engine.dispose()


def _validate(spec: dict[str, Any], path: str, method: str, response: httpx.Response) -> None:
    """Statuskoden er deklareret for operationen, og body matcher dens schema i 04."""
    declared = spec["paths"][path][method]["responses"]
    assert str(response.status_code) in declared, (path, method, response.status_code)
    entry = declared[str(response.status_code)]
    if "$ref" in entry:
        entry = spec["components"]["responses"][entry["$ref"].rsplit("/", 1)[1]]
    media = response.headers["content-type"].split(";")[0]
    schema = entry["content"][media]["schema"]
    registry: Registry[Any] = Registry().with_resource(
        SPEC_URI, Resource.from_contents(_absolute_refs(spec), default_specification=DRAFT4)
    )
    OAS30Validator(_absolute_refs(schema), registry=registry).validate(response.json())


def _absolute_refs(node: Any) -> Any:
    """Inline-schemaer (fx listesvar) refererer `#/components/…`; gør dem absolutte mod 04.

    F4-12: `nullable: true` + `allOf` (fx `Project.program`) tolkes som »null eller allOf«,
    som er kontraktens hensigt (ORG-010/011); en streng OAS 3.0-validator afviser ellers null.
    """
    if isinstance(node, dict):
        if node.get("nullable") is True and "allOf" in node:
            rest = {k: v for k, v in node.items() if k != "nullable"}
            return {"anyOf": [_absolute_refs(rest), {"enum": [None]}]}
        return {
            k: f"{SPEC_URI}{v}" if k == "$ref" and v.startswith("#") else _absolute_refs(v)
            for k, v in node.items()
        }
    if isinstance(node, list):
        return [_absolute_refs(v) for v in node]
    return node


class Actor:
    """En identitet i én tenant med headers for tenant-scopede kald."""

    def __init__(self, tenant: SeededTenant, oid: uuid.UUID) -> None:
        self.tenant = tenant
        self.oid = oid

    def headers(self, tenant_id: uuid.UUID | None = None, **extra: str) -> dict[str, str]:
        tid = tenant_id or self.tenant.scope.tenant_id
        return {
            **bearer(self.tenant.entra_tenant_id, self.oid),
            "X-Tenant-ID": str(tid),
            **extra,
        }

    def post(self, key: str | None = None) -> dict[str, str]:
        return self.headers(**{"Idempotency-Key": key or f"key-{uuid.uuid4()}"})

    def patch(self, version: int) -> dict[str, str]:
        return self.headers(**{"If-Match": f'"{version}"'})


def admin_of(tenant: SeededTenant) -> Actor:
    return Actor(tenant, tenant.admin_object_id)


def _tid(tenant: SeededTenant) -> str:
    return str(tenant.scope.tenant_id)


async def _create_member(
    api: httpx.AsyncClient, admin: Actor, *, role: str = "MEMBER", name: str = "Bo Bruger"
) -> tuple[Actor, dict[str, Any]]:
    oid = uuid.uuid4()
    response = await api.post(
        f"{V}/tenants/{_tid(admin.tenant)}/members",
        headers=admin.post(),
        json={"entraObjectId": str(oid), "displayName": name, "role": role},
    )
    assert response.status_code == 201, response.text
    return Actor(admin.tenant, oid), response.json()


async def _create_unit(
    api: httpx.AsyncClient,
    admin: Actor,
    kind: str,
    admin_user_id: str,
    *,
    code: str | None = None,
    program_id: str | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "code": code or f"U{uuid.uuid4().hex[:6].upper()}",
        "name": f"{kind} unit",
        "administratorUserId": admin_user_id,
    }
    if program_id is not None:
        body["programId"] = program_id
    response = await api.post(f"{V}/{kind}", headers=admin.post(), json=body)
    assert response.status_code == 201, response.text
    return response.json()


async def _audit_count(factory: Factory, tenant: SeededTenant, action: str) -> int:
    async with tenant_transaction(factory, tenant.scope) as tx:
        return int(
            await tx.session.scalar(
                select(func.count()).select_from(AuditEvent).where(AuditEvent.action_type == action)
            )
            or 0
        )


# --------------------------------------------------------------------------- tenantmedlemmer


async def test_tenant_member_create_list_update_with_audit(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tenant = await create_tenant(session_factory, name="Org A")
    admin = admin_of(tenant)
    path = f"{V}/tenants/{_tid(tenant)}/members"

    oid = uuid.uuid4()
    created = await api.post(
        path,
        headers=admin.post(),
        json={
            "entraObjectId": str(oid),
            "displayName": "Mia Medlem",
            "email": "mia@example.test",
            "role": "MEMBER",
        },
    )
    assert created.status_code == 201
    _validate(openapi_spec, "/tenants/{tenantId}/members", "post", created)
    member = created.json()
    assert member["role"] == "MEMBER" and member["isActive"] and member["version"] >= 1

    # F4-03: uden entra_directory_id bruges administratorens Entra tenant-ID.
    async with tenant_transaction(session_factory, tenant.scope) as tx:
        user = await tx.session.get(User, uuid.UUID(member["id"]))
        assert user is not None and user.entra_tenant_id == tenant.entra_tenant_id

    listed = await api.get(path, headers=admin.headers())
    assert listed.status_code == 200
    _validate(openapi_spec, "/tenants/{tenantId}/members", "get", listed)
    assert {m["id"] for m in listed.json()["items"]} == {str(tenant.admin_user_id), member["id"]}

    promoted = await api.patch(
        f"{path}/{member['id']}",
        headers=admin.patch(member["version"]),
        json={"role": "TENANT_ADMIN"},
    )
    assert promoted.status_code == 200
    _validate(openapi_spec, "/tenants/{tenantId}/members/{memberId}", "patch", promoted)
    assert promoted.json()["role"] == "TENANT_ADMIN"
    assert promoted.json()["version"] == member["version"] + 1  # F4-01: også ved ren rolleskift

    # IAM-010: rolle- og medlemskabsændringer auditlogges.
    assert await _audit_count(session_factory, tenant, "tenant_member.created") == 1
    assert await _audit_count(session_factory, tenant, "tenant_member.updated") == 1


async def test_tenant_member_uses_tenant_entra_directory(
    api: httpx.AsyncClient, session_factory: Factory, owner_engine: Any
) -> None:
    tenant = await create_tenant(session_factory)
    directory = uuid.uuid4()
    async with tenant_transaction(session_factory, tenant.scope) as tx:
        tenant_row = await tx.session.get(Tenant, tenant.scope.tenant_id)
        assert tenant_row is not None
        tenant_row.entra_directory_id = directory
    _, member = await _create_member(api, admin_of(tenant))
    async with tenant_transaction(session_factory, tenant.scope) as tx:
        user = await tx.session.get(User, uuid.UUID(member["id"]))
        assert user is not None and user.entra_tenant_id == directory


async def test_duplicate_identity_and_validation(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    path = f"{V}/tenants/{_tid(tenant)}/members"
    body = {"entraObjectId": str(admin.oid), "displayName": "Dublet", "role": "MEMBER"}
    duplicate = await api.post(path, headers=admin.post(), json=body)
    assert duplicate.status_code == 409
    _validate(openapi_spec, "/tenants/{tenantId}/members", "post", duplicate)

    for bad in (
        {"entraObjectId": "x", "displayName": "A", "role": "MEMBER"},
        {"entraObjectId": str(uuid.uuid4()), "displayName": "   ", "role": "MEMBER"},
        {"entraObjectId": str(uuid.uuid4()), "displayName": "A", "role": "VIEWER"},
        {"entraObjectId": str(uuid.uuid4()), "displayName": "A", "role": "MEMBER", "email": "x"},
    ):
        response = await api.post(path, headers=admin.post(), json=bad)
        assert response.status_code == 422, bad
        _validate(openapi_spec, "/tenants/{tenantId}/members", "post", response)

    missing_key = await api.post(path, headers=admin.headers(), json=body)
    assert missing_key.status_code == 422
    empty_patch = await api.patch(f"{path}/{tenant.admin_user_id}", headers=admin.patch(1), json={})
    assert empty_patch.status_code == 422


async def test_last_tenant_admin_is_protected(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    path = f"{V}/tenants/{_tid(tenant)}/members/{tenant.admin_user_id}"
    listed = (await api.get(f"{V}/tenants/{_tid(tenant)}/members", headers=admin.headers())).json()
    version = listed["items"][0]["version"]
    for change in ({"role": "MEMBER"}, {"isActive": False}):
        response = await api.patch(path, headers=admin.patch(version), json=change)
        assert response.status_code == 409, change
        _validate(openapi_spec, "/tenants/{tenantId}/members/{memberId}", "patch", response)

    # Med en anden aktiv administrator må den første godt nedgraderes.
    await _create_member(api, admin, role="TENANT_ADMIN", name="Anden admin")
    demoted = await api.patch(path, headers=admin.patch(version), json={"role": "MEMBER"})
    assert demoted.status_code == 200
    assert demoted.json()["role"] == "MEMBER"
    # … og mister straks retten til at administrere (06 Fase 4 exit-kriterie).
    forbidden = await api.get(f"{V}/tenants/{_tid(tenant)}/members", headers=admin.headers())
    assert forbidden.status_code == 403


async def test_deactivated_member_loses_access_immediately_and_can_be_reactivated(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    actor, member = await _create_member(api, admin)
    assert (await api.get(f"{V}/programs", headers=actor.headers())).status_code == 200

    path = f"{V}/tenants/{_tid(tenant)}/members/{member['id']}"
    off = await api.patch(path, headers=admin.patch(member["version"]), json={"isActive": False})
    assert off.status_code == 200 and off.json()["isActive"] is False
    assert off.json()["user"]["isActive"] is False
    assert (await api.get(f"{V}/programs", headers=actor.headers())).status_code == 404

    on = await api.patch(path, headers=admin.patch(off.json()["version"]), json={"isActive": True})
    assert on.status_code == 200 and on.json()["isActive"] is True
    assert (await api.get(f"{V}/programs", headers=actor.headers())).status_code == 200


async def test_member_without_unit_admin_cannot_read_or_manage_tenant_members(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tenant = await create_tenant(session_factory)
    actor, member = await _create_member(api, admin_of(tenant))
    path = f"{V}/tenants/{_tid(tenant)}/members"
    listed = await api.get(path, headers=actor.headers())
    assert listed.status_code == 403
    _validate(openapi_spec, "/tenants/{tenantId}/members", "get", listed)
    created = await api.post(
        path,
        headers=actor.post(),
        json={"entraObjectId": str(uuid.uuid4()), "displayName": "X", "role": "TENANT_ADMIN"},
    )
    assert created.status_code == 403  # ingen rolleeskalering
    patched = await api.patch(
        f"{path}/{member['id']}",
        headers=actor.patch(member["version"]),
        json={"role": "TENANT_ADMIN"},
    )
    assert patched.status_code == 403
    assert await _audit_count(session_factory, tenant, "tenant_member.updated") == 0


# --------------------------------------------------------------------------- programmer/projekter


async def test_program_and_project_lifecycle(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    admin_id = str(tenant.admin_user_id)

    program = await _create_unit(api, admin, "programs", admin_id, code="PRG-1")
    assert program["unitType"] == "PROGRAM" and program["code"] == "PRG-1"
    project = await _create_unit(api, admin, "projects", admin_id, program_id=program["id"])
    assert project["program"]["id"] == program["id"]  # ORG-011
    standalone = await _create_unit(api, admin, "projects", admin_id)
    assert standalone["program"] is None  # ORG-010

    for path, tmpl in (("programs", "/programs"), ("projects", "/projects")):
        listed = await api.get(f"{V}/{path}", headers=admin.headers())
        assert listed.status_code == 200
        _validate(openapi_spec, tmpl, "get", listed)
    got = await api.get(f"{V}/projects/{project['id']}", headers=admin.headers())
    assert got.status_code == 200
    _validate(openapi_spec, "/projects/{projectId}", "get", got)

    # Program-ID via projekt-stien og omvendt → 404 (logiske ressourcer, CP-01).
    assert (
        await api.get(f"{V}/projects/{program['id']}", headers=admin.headers())
    ).status_code == 404
    assert (
        await api.get(f"{V}/programs/{project['id']}", headers=admin.headers())
    ).status_code == 404

    updated = await api.patch(
        f"{V}/programs/{program['id']}",
        headers=admin.patch(program["version"]),
        json={"name": "Nyt navn", "description": "Beskrivelse", "code": "IGNORED"},
    )
    assert updated.status_code == 200
    _validate(openapi_spec, "/programs/{programId}", "patch", updated)
    assert updated.json()["code"] == "PRG-1"  # unit code er uforanderlig
    assert updated.json()["version"] == program["version"] + 1

    stale = await api.patch(
        f"{V}/programs/{program['id']}",
        headers=admin.patch(program["version"]),
        json={"name": "Forældet"},
    )
    assert stale.status_code == 412
    _validate(openapi_spec, "/programs/{programId}", "patch", stale)

    detached = await api.patch(
        f"{V}/projects/{project['id']}",
        headers=admin.patch(project["version"]),
        json={"programId": None, "isActive": False},
    )
    assert detached.status_code == 200
    assert detached.json()["program"] is None and detached.json()["isActive"] is False

    assert await _audit_count(session_factory, tenant, "unit.created") == 3
    assert await _audit_count(session_factory, tenant, "unit.updated") == 2  # ingen ved 412
    assert await _audit_count(session_factory, tenant, "unit_membership.created") == 3


async def test_unit_validation_and_conflicts(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    admin_id = str(tenant.admin_user_id)
    project = await _create_unit(api, admin, "projects", admin_id, code="DUP")

    duplicate = await api.post(
        f"{V}/programs",
        headers=admin.post(),
        json={"code": "DUP", "name": "X", "administratorUserId": admin_id},
    )
    assert duplicate.status_code == 409  # koden er unik pr. tenant – på tværs af typer
    _validate(openapi_spec, "/programs", "post", duplicate)

    cases = [
        ("programs", {"code": "a", "name": "X", "administratorUserId": admin_id}),
        ("programs", {"code": "OK1", "name": "", "administratorUserId": admin_id}),
        ("programs", {"code": "OK2", "name": "X", "administratorUserId": str(uuid.uuid4())}),
        (
            "projects",
            {
                "code": "OK3",
                "name": "X",
                "administratorUserId": admin_id,
                "programId": project["id"],
            },
        ),
    ]
    for path, body in cases:
        response = await api.post(f"{V}/{path}", headers=admin.post(), json=body)
        assert response.status_code == 422, body
        _validate(openapi_spec, f"/{path}", "post", response)

    blank = await api.patch(
        f"{V}/projects/{project['id']}", headers=admin.patch(project["version"]), json={"name": " "}
    )
    assert blank.status_code == 422


async def test_same_unit_code_allowed_in_other_tenant(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    tenant_a = await create_tenant(session_factory)
    tenant_b = await create_tenant(session_factory)
    await _create_unit(api, admin_of(tenant_a), "programs", str(tenant_a.admin_user_id), code="X1")
    await _create_unit(api, admin_of(tenant_b), "programs", str(tenant_b.admin_user_id), code="X1")


async def test_only_tenant_admin_creates_or_updates_units(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    actor, member = await _create_member(api, admin)
    project = await _create_unit(api, admin, "projects", member["id"])  # actor er UNIT_ADMIN

    created = await api.post(
        f"{V}/projects",
        headers=actor.post(),
        json={"code": "NOPE", "name": "X", "administratorUserId": member["id"]},
    )
    assert created.status_code == 403  # UX-A35
    _validate(openapi_spec, "/projects", "post", created)
    updated = await api.patch(
        f"{V}/projects/{project['id']}", headers=actor.patch(project["version"]), json={"name": "Y"}
    )
    assert updated.status_code == 403
    _validate(openapi_spec, "/projects/{projectId}", "patch", updated)


async def test_unit_visibility_follows_membership(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    admin_id = str(tenant.admin_user_id)
    actor, member = await _create_member(api, admin)
    visible = await _create_unit(api, admin, "projects", admin_id, code="VIS")
    hidden = await _create_unit(api, admin, "projects", admin_id, code="HID")
    added = await api.post(
        f"{V}/units/PROJECT/{visible['id']}/members",
        headers=admin.post(),
        json={"userId": member["id"], "role": "USER"},
    )
    assert added.status_code == 201

    listed = (await api.get(f"{V}/projects", headers=actor.headers())).json()
    assert [p["code"] for p in listed["items"]] == ["VIS"]
    assert (
        await api.get(f"{V}/projects/{hidden['id']}", headers=actor.headers())
    ).status_code == 404
    # Inaktiv enhed er usynlig for ikke-administratorer, men ikke for tenantadmin.
    await api.patch(
        f"{V}/projects/{visible['id']}",
        headers=admin.patch(visible["version"]),
        json={"isActive": False},
    )
    assert (await api.get(f"{V}/projects", headers=actor.headers())).json()["items"] == []
    assert len((await api.get(f"{V}/projects", headers=admin.headers())).json()["items"]) == 2


async def test_pagination_and_invalid_cursor(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    for code in ("P1", "P2", "P3"):
        await _create_unit(api, admin, "programs", str(tenant.admin_user_id), code=code)
    first = await api.get(f"{V}/programs", params={"limit": 2}, headers=admin.headers())
    body = first.json()
    assert [p["code"] for p in body["items"]] == ["P1", "P2"]
    assert body["meta"] == {"limit": 2, "hasMore": True, "nextCursor": body["meta"]["nextCursor"]}
    second = await api.get(
        f"{V}/programs",
        params={"limit": 2, "cursor": body["meta"]["nextCursor"]},
        headers=admin.headers(),
    )
    assert [p["code"] for p in second.json()["items"]] == ["P3"]
    assert second.json()["meta"]["hasMore"] is False
    assert second.json()["meta"]["nextCursor"] is None
    _validate(openapi_spec, "/programs", "get", second)

    for params in ({"cursor": "not-a-cursor"}, {"limit": 0}, {"limit": 201}):
        assert (
            await api.get(f"{V}/programs", params=params, headers=admin.headers())
        ).status_code == 422


# --------------------------------------------------------------------------- idempotency (F4-08)


async def test_idempotency_replay_and_key_reuse(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    body = {"code": "IDEM", "name": "Idem", "administratorUserId": str(tenant.admin_user_id)}
    headers = admin.post("idem-key-0001")

    first, second = [await api.post(f"{V}/programs", headers=headers, json=body) for _ in "ab"]
    assert first.status_code == second.status_code == 201
    assert first.json() == second.json()
    _validate(openapi_spec, "/programs", "post", second)

    other = await api.post(f"{V}/programs", headers=headers, json={**body, "name": "Andet"})
    assert other.status_code == 409
    _validate(openapi_spec, "/programs", "post", other)

    concurrent = await asyncio.gather(
        *[
            api.post(
                f"{V}/programs", headers=admin.post("idem-key-0002"), json={**body, "code": "C2"}
            )
            for _ in range(4)
        ]
    )
    assert {r.status_code for r in concurrent} == {201}
    assert len({r.json()["id"] for r in concurrent}) == 1

    async with tenant_transaction(session_factory, tenant.scope) as tx:
        count = await tx.session.scalar(select(func.count()).select_from(OrganizationalUnit))
    assert count == 2
    assert await _audit_count(session_factory, tenant, "unit.created") == 2


async def test_failed_request_does_not_consume_idempotency_key(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    headers = admin.post("retry-key-0001")
    bad = {"code": "RT", "name": "X", "administratorUserId": str(uuid.uuid4())}
    assert (await api.post(f"{V}/programs", headers=headers, json=bad)).status_code == 422
    good = {**bad, "administratorUserId": str(tenant.admin_user_id)}
    assert (await api.post(f"{V}/programs", headers=headers, json=good)).status_code == 201


# --------------------------------------------------------------------------- enhedsmedlemmer


async def test_unit_members_roles_per_unit_and_admin_rules(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    admin_id = str(tenant.admin_user_id)
    unit_admin, ua = await _create_member(api, admin, name="Una Admin")
    user, us = await _create_member(api, admin, name="Ulf Bruger")
    project = await _create_unit(api, admin, "projects", ua["id"])  # ua er primær admin
    program = await _create_unit(api, admin, "programs", admin_id)
    members_path = f"{V}/units/PROJECT/{project['id']}/members"
    tmpl = "/units/{unitType}/{unitId}/members"

    # Enhedsadmin tilføjer eksisterende tenantbruger og kan læse tenantmedlemmer (F4-05).
    assert (
        await api.get(f"{V}/tenants/{_tid(tenant)}/members", headers=unit_admin.headers())
    ).status_code == 200
    added = await api.post(
        members_path, headers=unit_admin.post(), json={"userId": us["id"], "role": "USER"}
    )
    assert added.status_code == 201
    _validate(openapi_spec, tmpl, "post", added)
    again = await api.post(
        members_path, headers=unit_admin.post(), json={"userId": us["id"], "role": "USER"}
    )
    assert again.status_code == 409  # F4-10

    # IAM-006: forskellige roller i forskellige enheder.
    in_program = await api.post(
        f"{V}/units/PROGRAM/{program['id']}/members",
        headers=admin.post(),
        json={"userId": us["id"], "role": "UNIT_ADMIN"},
    )
    assert in_program.status_code == 201

    listed = await api.get(members_path, headers=user.headers())  # medlemmer må læse
    assert listed.status_code == 200
    _validate(openapi_spec, tmpl, "get", listed)
    assert {m["user"]["displayName"] for m in listed.json()["items"]} == {"Una Admin", "Ulf Bruger"}

    # USER kan ikke administrere medlemskaber (IAM-003, UX-A36).
    as_user = await api.patch(
        f"{members_path}/{us['id']}",
        headers=user.patch(added.json()["version"]),
        json={"role": "UNIT_ADMIN"},
    )
    assert as_user.status_code == 403
    _validate(openapi_spec, f"{tmpl}/{{memberId}}", "patch", as_user)

    # Enhedsadmin for projektet er ikke medlem af programmet → 404 (ingen lækage).
    foreign = await api.get(
        f"{V}/units/PROGRAM/{program['id']}/members", headers=unit_admin.headers()
    )
    assert foreign.status_code == 404

    # Primær administrator beskyttes (F4-07).
    primary = (await api.get(members_path, headers=admin.headers())).json()["items"]
    primary_member = next(m for m in primary if m["id"] == ua["id"])
    for change in ({"role": "USER"}, {"isActive": False}):
        blocked = await api.patch(
            f"{members_path}/{ua['id']}",
            headers=admin.patch(primary_member["version"]),
            json=change,
        )
        assert blocked.status_code == 409, change

    # Fjern adgang → mister straks adgang til enheden (06 Fase 4 exit-kriterie).
    removed = await api.patch(
        f"{members_path}/{us['id']}",
        headers=unit_admin.patch(added.json()["version"]),
        json={"isActive": False},
    )
    assert removed.status_code == 200 and removed.json()["isActive"] is False
    _validate(openapi_spec, f"{tmpl}/{{memberId}}", "patch", removed)
    assert (await api.get(members_path, headers=user.headers())).status_code == 404
    assert (
        await api.get(f"{V}/projects/{project['id']}", headers=user.headers())
    ).status_code == 404
    # … men beholder sin rolle i programmet.
    assert (
        await api.get(f"{V}/programs/{program['id']}", headers=user.headers())
    ).status_code == 200

    assert await _audit_count(session_factory, tenant, "unit_membership.updated") == 1


async def test_unit_member_validation(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    project = await _create_unit(api, admin, "projects", str(tenant.admin_user_id))
    path = f"{V}/units/PROJECT/{project['id']}/members"
    unknown = await api.post(
        path, headers=admin.post(), json={"userId": str(uuid.uuid4()), "role": "USER"}
    )
    assert unknown.status_code == 422
    _validate(openapi_spec, "/units/{unitType}/{unitId}/members", "post", unknown)
    viewer = await api.post(
        path, headers=admin.post(), json={"userId": str(tenant.admin_user_id), "role": "VIEWER"}
    )
    assert viewer.status_code == 422
    wrong_type = await api.get(
        f"{V}/units/PROGRAM/{project['id']}/members", headers=admin.headers()
    )
    assert wrong_type.status_code == 404
    missing = await api.patch(
        f"{path}/{uuid.uuid4()}", headers=admin.patch(1), json={"role": "USER"}
    )
    assert missing.status_code == 404


async def test_concurrent_unit_member_updates_exactly_one_wins(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    _, member = await _create_member(api, admin)
    project = await _create_unit(api, admin, "projects", str(tenant.admin_user_id))
    path = f"{V}/units/PROJECT/{project['id']}/members"
    added = (
        await api.post(path, headers=admin.post(), json={"userId": member["id"], "role": "USER"})
    ).json()
    responses = await asyncio.gather(
        *[
            api.patch(
                f"{path}/{member['id']}",
                headers=admin.patch(added["version"]),
                json={"role": "UNIT_ADMIN" if i % 2 else "USER"},
            )
            for i in range(5)
        ]
    )
    assert sorted(r.status_code for r in responses) == [200, 412, 412, 412, 412]


# --------------------------------------------------------------------------- cross-tenant (Gate E)


async def test_cross_tenant_access_is_404_without_data(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tenant_a = await create_tenant(session_factory, name="Same")
    tenant_b = await create_tenant(session_factory, name="Same")
    admin_a, admin_b = admin_of(tenant_a), admin_of(tenant_b)
    program_a = await _create_unit(api, admin_a, "programs", str(tenant_a.admin_user_id))
    _, member_a = await _create_member(api, admin_a)

    attempts = [
        # B-admin med egen tenant-header og A's ID'er.
        ("get", f"{V}/programs/{program_a['id']}", admin_b.headers(), None),
        ("patch", f"{V}/programs/{program_a['id']}", admin_b.patch(1), {"name": "x"}),
        ("get", f"{V}/units/PROGRAM/{program_a['id']}/members", admin_b.headers(), None),
        (
            "post",
            f"{V}/units/PROGRAM/{program_a['id']}/members",
            admin_b.post(),
            {"userId": str(tenant_b.admin_user_id), "role": "USER"},
        ),
        (
            "patch",
            f"{V}/tenants/{_tid(tenant_b)}/members/{member_a['id']}",
            admin_b.patch(1),
            {"isActive": False},
        ),
        # B-admin med manipuleret path-tenantId og header.
        ("get", f"{V}/tenants/{_tid(tenant_a)}/members", admin_b.headers(), None),
        ("get", f"{V}/programs", admin_b.headers(tenant_a.scope.tenant_id), None),
        (
            "get",
            f"{V}/tenants/{_tid(tenant_a)}/members",
            admin_b.headers(tenant_a.scope.tenant_id),
            None,
        ),
    ]
    for method, url, headers, body in attempts:
        response = await api.request(method.upper(), url, headers=headers, json=body)
        assert response.status_code == 404, (method, url, response.status_code)
        assert response.json()["code"] == "NOT_FOUND"
        assert program_a["code"] not in response.text and member_a["id"] not in response.text

    # Fremmed bruger kan ikke gøres til administrator af egen enhed (same-tenant FK).
    program_b = await _create_unit(api, admin_b, "programs", str(tenant_b.admin_user_id))
    cross_user = await api.post(
        f"{V}/units/PROGRAM/{program_b['id']}/members",
        headers=admin_b.post(),
        json={"userId": member_a["id"], "role": "USER"},
    )
    assert cross_user.status_code == 422
    cross_admin = await api.post(
        f"{V}/programs",
        headers=admin_b.post(),
        json={"code": "XT", "name": "X", "administratorUserId": member_a["id"]},
    )
    assert cross_admin.status_code == 422
    _validate(openapi_spec, "/programs", "post", cross_admin)
