"""07 stopkriterie 2 / F-001 (rolle-delen): risk_identity_definer/-resolver og
resolve_identity_tenants med 0/1/flere tenants, deaktiverede brugere og forfalskede identiteter.
`GET /me` selv implementeres i Fase 3."""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import text, update
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.infrastructure.db.enums import TenantRole, TenantStatus, UserStatus
from app.infrastructure.db.identity import resolve_identity_tenants
from app.infrastructure.db.models import Tenant, TenantUserRole, User
from app.infrastructure.db.tenant_session import tenant_transaction
from tests.integration.conftest import MigratedDatabase
from tests.integration.factories import SeededTenant, create_tenant

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

Factory = async_sessionmaker[AsyncSession]


async def _add_identity(
    factory: Factory,
    tenant: SeededTenant,
    entra_tid: uuid.UUID,
    entra_oid: uuid.UUID,
    *,
    admin: bool = False,
    deactivated: bool = False,
) -> uuid.UUID:
    async with tenant_transaction(factory, tenant.scope) as tx:
        user = User(
            tenant_id=tenant.scope.tenant_id,
            entra_tenant_id=entra_tid,
            entra_object_id=entra_oid,
            display_name="Person",
        )
        if deactivated:
            user.status = UserStatus.DEACTIVATED
            user.deactivated_at = datetime.now(UTC)
        tx.session.add(user)
        await tx.session.flush()
        if admin:
            tx.session.add(
                TenantUserRole(
                    tenant_id=tenant.scope.tenant_id, user_id=user.id, role=TenantRole.TENANT_ADMIN
                )
            )
        return user.id


async def test_resolver_returns_only_active_memberships(
    session_factory: Factory, resolver_engine: AsyncEngine
) -> None:
    tid, oid = uuid.uuid4(), uuid.uuid4()
    alpha = await create_tenant(session_factory, name="Alpha")
    beta = await create_tenant(session_factory, name="Beta")
    suspended = await create_tenant(session_factory, name="Suspended")
    deactivated = await create_tenant(session_factory, name="Deactivated")

    alpha_user = await _add_identity(session_factory, alpha, tid, oid, admin=True)
    beta_user = await _add_identity(session_factory, beta, tid, oid)
    await _add_identity(session_factory, suspended, tid, oid)
    await _add_identity(session_factory, deactivated, tid, oid, deactivated=True)
    async with tenant_transaction(session_factory, suspended.scope) as tx:
        await tx.session.execute(
            update(Tenant)
            .where(Tenant.id == suspended.scope.tenant_id)
            .values(status=TenantStatus.SUSPENDED)
        )

    result = await resolve_identity_tenants(resolver_engine, tid, oid)
    assert [(r.tenant_id, r.user_id, r.tenant_name, r.is_company_admin) for r in result] == [
        (alpha.scope.tenant_id, alpha_user, "Alpha", True),
        (beta.scope.tenant_id, beta_user, "Beta", False),
    ]


async def test_resolver_single_and_zero_tenants(
    session_factory: Factory, resolver_engine: AsyncEngine
) -> None:
    tenant = await create_tenant(session_factory, name="Solo")
    single = await resolve_identity_tenants(
        resolver_engine, tenant.entra_tenant_id, tenant.admin_object_id
    )
    assert [(r.tenant_id, r.is_company_admin) for r in single] == [(tenant.scope.tenant_id, True)]

    # Forfalsket oid, forfalsket tid og ukendt identitet giver ingen tenants.
    assert (
        await resolve_identity_tenants(resolver_engine, tenant.entra_tenant_id, uuid.uuid4()) == []
    )
    assert (
        await resolve_identity_tenants(resolver_engine, uuid.uuid4(), tenant.admin_object_id) == []
    )


async def test_resolve_rejects_non_uuid_input(resolver_engine: AsyncEngine) -> None:
    with pytest.raises(TypeError):
        await resolve_identity_tenants(resolver_engine, "tid", uuid.uuid4())  # type: ignore[arg-type]


async def test_resolver_role_cannot_read_tables(resolver_engine: AsyncEngine) -> None:
    for table in ("users", "tenants", "tenant_user_roles", "risks"):
        with pytest.raises(ProgrammingError, match="permission denied"):
            async with resolver_engine.connect() as conn:
                await conn.execute(text(f"SELECT 1 FROM risk_management.{table} LIMIT 1"))


async def test_runtime_role_cannot_execute_resolver(app_engine: AsyncEngine) -> None:
    with pytest.raises(ProgrammingError, match="permission denied"):
        async with app_engine.connect() as conn:
            await conn.execute(
                text("SELECT * FROM risk_management.resolve_identity_tenants(:a, :b)"),
                {"a": uuid.uuid4(), "b": uuid.uuid4()},
            )


async def test_role_bootstrap_matches_02b(
    owner_engine: AsyncEngine, test_database: MigratedDatabase
) -> None:
    async with owner_engine.connect() as conn:
        roles = {
            row.rolname: (row.rolcanlogin, row.rolbypassrls, row.rolsuper)
            for row in await conn.execute(
                text(
                    "SELECT rolname, rolcanlogin, rolbypassrls, rolsuper FROM pg_roles "
                    "WHERE rolname IN ('risk_identity_definer','risk_identity_resolver','risk_app')"
                )
            )
        }
        function = (
            await conn.execute(
                text(
                    "SELECT p.proowner::regrole::text AS owner, p.prosecdef, "
                    "  has_function_privilege(:resolver, p.oid, 'EXECUTE') AS resolver_exec, "
                    "  has_function_privilege(:app, p.oid, 'EXECUTE') AS app_exec, "
                    "  has_function_privilege('risk_app', p.oid, 'EXECUTE') AS app_group_exec, "
                    "  EXISTS (SELECT 1 FROM aclexplode(p.proacl) a WHERE a.grantee = 0 "
                    "          AND a.privilege_type = 'EXECUTE') AS public_exec "
                    "FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
                    "WHERE n.nspname = 'risk_management' AND p.proname = 'resolve_identity_tenants'"
                ),
                {"resolver": test_database.resolver_role, "app": test_database.app_role},
            )
        ).one()
    assert roles == {
        "risk_identity_definer": (False, True, False),
        "risk_identity_resolver": (False, False, False),
        "risk_app": (False, False, False),
    }
    assert function.owner == "risk_identity_definer"
    assert function.prosecdef is True
    assert function.resolver_exec is True
    assert function.app_exec is False
    assert function.app_group_exec is False
    assert function.public_exec is False
