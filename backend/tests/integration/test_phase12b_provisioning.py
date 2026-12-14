"""Fase 12b mod PostgreSQL: leverandørstyret tenantprovisionering (ONB-007, F12-13).

CR-2026-12-14-onb007-tenant-provisioning §7: oprettelse + audit, getMe/guide/skabelon (B4),
idempotens, konflikter uden delvise rækker, dedikeret tilstand (B5), runtime-rolle uden
privilegier, tenantisolation og CLI-ledningsføring (exitkoder, JSON uden PII).
"""

import io
import json
import uuid
from typing import Any

import httpx
import psycopg
import pytest
from pydantic import SecretStr
from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine

from app.application.provisioning import ProvisioningResult, TenantProvisioningService
from app.core.config import Settings
from app.domain.provisioning import (
    ProvisioningConflictError,
    TenantProvisioningRequest,
    parse_provisioning_request,
)
from app.domain.tenant_scope import TenantScope
from app.infrastructure.db.enums import PreferredLanguage, TemplateStatus, TenantRole, UserStatus
from app.infrastructure.db.identity import resolve_identity_tenants
from app.infrastructure.db.models import (
    AuditEvent,
    ProductTemplateVersion,
    Tenant,
    TenantUserRole,
    User,
)
from app.infrastructure.db.repositories.provisioning import ProvisioningRepository
from app.infrastructure.db.tenant_session import tenant_transaction
from app.provisioning.__main__ import (
    EXIT_CONFLICT,
    EXIT_NO_TEMPLATE,
    EXIT_OK,
    main,
)
from tests.integration.conftest import MigratedDatabase
from tests.integration.factories import create_tenant
from tests.integration.test_phase4_api import Factory, V, _validate
from tests.tokens import bearer

pytestmark = [pytest.mark.integration]

ADMIN_NAME = "Olanda Admin"
ADMIN_EMAIL = "admin@olanda.example"


def _code() -> str:
    return f"T{uuid.uuid4().hex[:10].upper()}"


def _request(
    *,
    code: str | None = None,
    directory: uuid.UUID | None = None,
    oid: uuid.UUID | None = None,
    email: str | None = None,
    dedicated: uuid.UUID | None = None,
    language: str = "da",
) -> TenantProvisioningRequest:
    return parse_provisioning_request(
        code=code or _code(),
        name="Olanda ApS",
        entra_directory_id=str(directory or uuid.uuid4()),
        admin_object_id=str(oid or uuid.uuid4()),
        admin_display_name=ADMIN_NAME,
        admin_email=email,
        admin_language=language,
        dedicated_entra_client_id=str(dedicated) if dedicated else None,
    )


def _service(factory: Factory, resolver_engine: AsyncEngine) -> TenantProvisioningService:
    return TenantProvisioningService(factory, resolver_engine)


async def _snapshot(factory: Factory, tenant_id: uuid.UUID) -> dict[str, Any]:
    async with tenant_transaction(factory, TenantScope(tenant_id)) as tx:
        session = tx.session
        return {
            "tenant": (await session.execute(select(Tenant))).scalars().all(),
            "users": (await session.execute(select(User))).scalars().all(),
            "roles": (await session.execute(select(TenantUserRole))).scalars().all(),
            "audit": (await session.execute(select(AuditEvent).order_by(AuditEvent.id)))
            .scalars()
            .all(),
        }


async def _latest_published(factory: Factory, tenant_id: uuid.UUID) -> uuid.UUID:
    async with tenant_transaction(factory, TenantScope(tenant_id)) as tx:
        value = await tx.session.scalar(
            select(ProductTemplateVersion.id)
            .where(ProductTemplateVersion.status == TemplateStatus.PUBLISHED)
            .order_by(ProductTemplateVersion.version_no.desc())
            .limit(1)
        )
        assert value is not None
        return uuid.UUID(str(value))


# --------------------------------------------------------------------------- oprettelse og audit


@pytest.mark.anyio
async def test_provisioning_creates_tenant_admin_role_and_audit_in_one_transaction(
    session_factory: Factory, resolver_engine: AsyncEngine
) -> None:
    request = _request(email=ADMIN_EMAIL, language="en")
    result = await _service(session_factory, resolver_engine).provision(
        request, correlation="exec-provision-1"
    )
    assert result.result == "created"

    data = await _snapshot(session_factory, result.tenant_id)
    [tenant] = data["tenant"]
    assert tenant.id == result.tenant_id
    assert (tenant.code, tenant.name) == (request.code, "Olanda ApS")
    assert tenant.entra_directory_id == request.entra_directory_id
    assert tenant.uses_central_saas_app is True and tenant.entra_client_id is None
    assert tenant.onboarding_completed_at is None  # ONB-002: guiden tilbydes
    assert tenant.template_version_id == await _latest_published(session_factory, tenant.id)

    [user] = data["users"]
    assert user.id == result.admin_user_id
    assert (user.entra_tenant_id, user.entra_object_id) == (
        request.entra_directory_id,
        request.admin_object_id,
    )
    assert (user.display_name, user.email) == (ADMIN_NAME, ADMIN_EMAIL)
    assert user.preferred_language == PreferredLanguage.EN
    assert user.status == UserStatus.ACTIVE

    [role] = data["roles"]
    assert (role.user_id, role.role, role.granted_by) == (user.id, TenantRole.TENANT_ADMIN, None)

    provisioned, member = data["audit"]
    assert (provisioned.action_type, provisioned.object_type, provisioned.object_id) == (
        "tenant.provisioned",
        "tenant",
        tenant.id,
    )
    assert provisioned.actor_user_id is None and member.actor_user_id is None
    assert provisioned.after_data == {
        "code": request.code,
        "name": "Olanda ApS",
        "entraDirectoryId": str(request.entra_directory_id),
        "usesCentralSaasApp": True,
        "templateVersionId": str(tenant.template_version_id),
    }
    assert (member.action_type, member.object_id, member.after_data) == (
        "tenant_member.created",
        user.id,
        {"role": "TENANT_ADMIN", "isActive": True},
    )
    assert {provisioned.request_id, member.request_id} == {"exec-provision-1"}
    # IAM-014/F12-04: ingen personoplysninger i audit.
    serialized = json.dumps([provisioned.after_data, member.after_data])
    assert ADMIN_NAME not in serialized and ADMIN_EMAIL not in serialized


@pytest.mark.anyio
async def test_provisioned_admin_gets_me_onboarding_offer_and_pinned_template(
    session_factory: Factory,
    resolver_engine: AsyncEngine,
    api: httpx.AsyncClient,
    openapi_spec: dict[str, Any],
) -> None:
    request = _request()
    result = await _service(session_factory, resolver_engine).provision(request)
    auth = bearer(request.entra_directory_id, request.admin_object_id)

    me = await api.get(f"{V}/me", headers=auth)
    assert me.status_code == 200, me.text
    _validate(openapi_spec, "/me", "get", me)
    [summary] = me.json()["tenants"]
    assert summary["id"] == str(result.tenant_id)
    assert summary["tenantRole"] == "TENANT_ADMIN"

    headers = {**auth, "X-Tenant-ID": str(result.tenant_id)}
    tenant = await api.get(f"{V}/tenants/{result.tenant_id}", headers=headers)
    assert tenant.status_code == 200, tenant.text
    assert tenant.json()["onboardingCompletedAt"] is None
    assert tenant.json()["entraTenantId"] == str(request.entra_directory_id)

    # ONB-001/ONB-008 via F5-01: første Fase 5-kald instantierer den fastlåste skabelon.
    matrix = await api.get(f"{V}/tenants/{result.tenant_id}/matrix", headers=headers)
    assert matrix.status_code == 200, matrix.text
    _validate(openapi_spec, "/tenants/{tenantId}/matrix", "get", matrix)
    actions = [
        event.action_type for event in (await _snapshot(session_factory, result.tenant_id))["audit"]
    ]
    assert actions.count("tenant_template.instantiated") == 1

    # Den nye administrator kan straks oprette flere medlemmer (createTenantMember).
    created = await api.post(
        f"{V}/tenants/{result.tenant_id}/members",
        headers={**headers, "Idempotency-Key": f"key-{uuid.uuid4()}"},
        json={
            "entraObjectId": str(uuid.uuid4()),
            "displayName": "Anden Admin",
            "role": "TENANT_ADMIN",
        },
    )
    assert created.status_code == 201, created.text


# --------------------------------------------------------------------------- idempotens og konflikt


@pytest.mark.anyio
async def test_rerun_with_identical_input_is_idempotent(
    session_factory: Factory, resolver_engine: AsyncEngine
) -> None:
    service = _service(session_factory, resolver_engine)
    request = _request()
    first = await service.provision(request)
    before = await _snapshot(session_factory, first.tenant_id)

    second = await service.provision(request)

    assert second == ProvisioningResult("already_provisioned", first.tenant_id, first.admin_user_id)
    after = await _snapshot(session_factory, first.tenant_id)
    assert {k: len(v) for k, v in after.items()} == {k: len(v) for k, v in before.items()}


@pytest.mark.anyio
@pytest.mark.parametrize("variant", ["same_code", "same_directory", "same_directory_other_admin"])
async def test_conflicts_leave_no_partial_rows(
    session_factory: Factory, resolver_engine: AsyncEngine, variant: str
) -> None:
    service = _service(session_factory, resolver_engine)
    original = _request()
    created = await service.provision(original)
    before = await _snapshot(session_factory, created.tenant_id)

    new_oid = uuid.uuid4()
    conflicting = {
        "same_code": _request(code=original.code, oid=new_oid),
        "same_directory": _request(directory=original.entra_directory_id, oid=new_oid),
        "same_directory_other_admin": _request(
            code=original.code, directory=original.entra_directory_id, oid=new_oid
        ),
    }[variant]
    with pytest.raises(ProvisioningConflictError):
        await service.provision(conflicting)

    # Ingen profil blev oprettet for den nye identitet, og den eksisterende tenant er uændret.
    assert await resolve_identity_tenants(resolver_engine, conflicting.admin_identity) == []
    after = await _snapshot(session_factory, created.tenant_id)
    assert {k: len(v) for k, v in after.items()} == {k: len(v) for k, v in before.items()}


@pytest.mark.anyio
async def test_same_admin_with_different_tenant_data_is_a_conflict_not_a_noop(
    session_factory: Factory, resolver_engine: AsyncEngine
) -> None:
    service = _service(session_factory, resolver_engine)
    original = _request()
    await service.provision(original)
    with pytest.raises(ProvisioningConflictError):
        await service.provision(
            _request(directory=original.entra_directory_id, oid=original.admin_object_id)
        )


# --------------------------------------------------------------------------- dedikeret og sikkerhed


@pytest.mark.anyio
async def test_dedicated_installation_mode(
    session_factory: Factory, resolver_engine: AsyncEngine
) -> None:
    client_id = uuid.uuid4()
    request = _request(dedicated=client_id)
    result = await _service(session_factory, resolver_engine).provision(request)
    [tenant] = (await _snapshot(session_factory, result.tenant_id))["tenant"]
    assert tenant.uses_central_saas_app is False  # 02 ck_tenant_entra_model, IAM-015
    assert tenant.entra_client_id == client_id
    # Genkørsel er idempotent, men samme data uden dedikeret client ID er en konflikt.
    again = await _service(session_factory, resolver_engine).provision(request)
    assert again.result == "already_provisioned"
    with pytest.raises(ProvisioningConflictError):
        await _service(session_factory, resolver_engine).provision(
            _request(
                code=request.code,
                directory=request.entra_directory_id,
                oid=request.admin_object_id,
            )
        )


@pytest.mark.anyio
async def test_runs_as_unprivileged_runtime_role_and_cannot_see_other_tenants(
    session_factory: Factory, resolver_engine: AsyncEngine
) -> None:
    existing = await create_tenant(session_factory)
    result = await _service(session_factory, resolver_engine).provision(_request())

    async with tenant_transaction(session_factory, TenantScope(result.tenant_id)) as tx:
        role = (
            await tx.session.execute(
                text(
                    "SELECT r.rolsuper, r.rolbypassrls, "
                    "pg_get_userbyid(c.relowner) = current_user AS owns_tenants "
                    "FROM pg_roles r, pg_class c WHERE r.rolname = current_user "
                    "AND c.oid = 'risk_management.tenants'::regclass"
                )
            )
        ).one()
        assert (role.rolsuper, role.rolbypassrls, role.owns_tenants) == (False, False, False)
        # FORCE RLS: kun den provisionerede tenant er synlig i dens kontekst.
        visible = (await tx.session.execute(select(Tenant.id))).scalars().all()
        assert visible == [result.tenant_id]
        assert await ProvisioningRepository(tx).tenant_identity() is not None

    async with tenant_transaction(session_factory, existing.scope) as tx:
        assert (
            await tx.session.scalar(
                select(func.count()).select_from(User).where(User.tenant_id == result.tenant_id)
            )
            == 0
        )


# --------------------------------------------------------------------------- CLI (synkron)


def _settings(db: MigratedDatabase) -> Settings:
    return Settings(
        database_url=SecretStr(db.app_url),
        identity_resolver_database_url=SecretStr(db.resolver_url),
    )


def _run(db: MigratedDatabase, argv: list[str], env: dict[str, str]) -> tuple[int, dict[str, Any]]:
    out = io.StringIO()
    code = main(argv, env=env, settings=_settings(db), stdout=out)
    lines = out.getvalue().strip().splitlines()
    assert len(lines) == 1, lines
    return code, json.loads(lines[0])


def _owner_scalar(db: MigratedDatabase, query: str, *params: Any) -> Any:
    url = make_url(db.owner_url).set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(url) as conn:
        row = conn.execute(query, params).fetchone()
        return None if row is None else row[0]


def test_cli_from_environment_creates_then_reports_already_provisioned(
    test_database: MigratedDatabase,
) -> None:
    directory, oid, code = uuid.uuid4(), uuid.uuid4(), _code()
    env = {
        "RISK_PROVISION_CODE": code,
        "RISK_PROVISION_NAME": "Olanda ApS",
        "RISK_PROVISION_ENTRA_DIRECTORY_ID": str(directory),
        "RISK_PROVISION_ADMIN_OBJECT_ID": str(oid),
        "RISK_PROVISION_ADMIN_DISPLAY_NAME": ADMIN_NAME,
        "RISK_PROVISION_ADMIN_EMAIL": ADMIN_EMAIL,
        "CONTAINER_APP_JOB_EXECUTION_NAME": "job-risk-dev-provision-abc12",
    }
    status, body = _run(test_database, ["provision-tenant"], env)
    assert status == EXIT_OK and body["result"] == "created"
    assert set(body) == {"result", "tenantId", "adminUserId"}
    assert ADMIN_NAME not in json.dumps(body) and ADMIN_EMAIL not in json.dumps(body)
    assert (
        _owner_scalar(
            test_database,
            "SELECT count(*) FROM risk_management.audit_events "
            "WHERE tenant_id = %s AND request_id = %s",
            body["tenantId"],
            "job-risk-dev-provision-abc12",
        )
        == 2
    )

    status, again = _run(test_database, ["provision-tenant"], env)
    assert status == EXIT_OK
    assert again == {**body, "result": "already_provisioned"}

    # Kommandolinjen har forrang for miljøet: ny kode for samme directory → konflikt (exit 3).
    status, conflict = _run(test_database, ["provision-tenant", "--code", _code()], env)
    assert status == EXIT_CONFLICT and conflict["result"] == "conflict"
    assert code not in json.dumps(conflict)


def test_cli_without_published_template_changes_nothing(
    test_database: MigratedDatabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def _none(self: ProvisioningRepository) -> None:
        return None

    monkeypatch.setattr(ProvisioningRepository, "latest_published_template_id", _none)
    code = _code()
    argv = [
        "provision-tenant",
        "--code", code,
        "--name", "Olanda ApS",
        "--entra-directory-id", str(uuid.uuid4()),
        "--admin-object-id", str(uuid.uuid4()),
        "--admin-display-name", ADMIN_NAME,
    ]  # fmt: skip
    status, body = _run(test_database, argv, {})
    assert status == EXIT_NO_TEMPLATE and body["result"] == "no_published_template"
    assert (
        _owner_scalar(
            test_database, "SELECT count(*) FROM risk_management.tenants WHERE code = %s", code
        )
        == 0
    )
