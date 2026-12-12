"""Gate B/E, CP-02: RLS fejler lukket, cross-tenant-adgang afvises, og tenantkonteksten er
transaktionslokal (ingen lækage via pooled forbindelser). Kører som runtime-rollen risk_app."""

import uuid

import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.domain.errors import (
    BusinessRuleViolationError,
    InvalidReferenceError,
    PersistencePermissionError,
)
from app.infrastructure.database import create_engine, create_session_factory
from app.infrastructure.db.enums import UnitRole
from app.infrastructure.db.models import (
    OrganizationalUnit,
    ProductTemplateVersion,
    Risk,
    Tenant,
    UnitMembership,
    User,
)
from app.infrastructure.db.repository import TenantRepository
from app.infrastructure.db.tenant_session import tenant_transaction
from tests.integration.conftest import MigratedDatabase
from tests.integration.factories import SeededTenant, add_draft_risk, add_unit, create_tenant

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

Factory = async_sessionmaker[AsyncSession]


async def _two_tenants_with_risks(factory: Factory) -> tuple[SeededTenant, SeededTenant, dict]:
    # Overlappende navne og enhedskoder i to tenants (06 §10 testdata).
    a = await create_tenant(factory, name="Same name")
    b = await create_tenant(factory, name="Same name")
    ids: dict[str, uuid.UUID] = {}
    for key, tenant in (("a", a), ("b", b)):
        async with tenant_transaction(factory, tenant.scope) as tx:
            unit_id = await add_unit(tx, tenant.admin_user_id, code="SHARED-1")
            risk = await add_draft_risk(tx, unit_id, tenant.admin_user_id, title="Same title")
            ids[f"{key}_unit"], ids[f"{key}_risk"] = unit_id, risk.id
    return a, b, ids


async def test_runtime_login_role_is_not_privileged(
    owner_engine: AsyncEngine, test_database: MigratedDatabase
) -> None:
    """03: runtime-rollen er ikke owner, superuser eller BYPASSRLS."""
    async with owner_engine.connect() as conn:
        row = (
            await conn.execute(
                text(
                    "SELECT r.rolsuper, r.rolbypassrls, pg_has_role(r.oid, 'risk_app', 'USAGE'), "
                    "  EXISTS (SELECT 1 FROM pg_class c JOIN pg_namespace n "
                    "          ON n.oid = c.relnamespace "
                    "          WHERE n.nspname = 'risk_management' AND c.relowner = r.oid) "
                    "FROM pg_roles r WHERE r.rolname = :role"
                ),
                {"role": test_database.app_role},
            )
        ).one()
    assert tuple(row) == (False, False, True, False)


async def test_without_tenant_context_reads_nothing_and_writes_fail(
    session_factory: Factory,
) -> None:
    a, _, _ = await _two_tenants_with_risks(session_factory)
    async with session_factory() as session, session.begin():
        for model in (Tenant, User, OrganizationalUnit, Risk):
            assert await session.scalar(select(func.count()).select_from(model)) == 0
        # Produktskabeloner er globale referencedata uden RLS.
        assert await session.scalar(select(func.count()).select_from(ProductTemplateVersion)) == 1

    with pytest.raises(Exception) as exc_info:
        async with session_factory() as session, session.begin():
            session.add(
                User(
                    tenant_id=a.scope.tenant_id,
                    entra_tenant_id=uuid.uuid4(),
                    entra_object_id=uuid.uuid4(),
                    display_name="No context",
                )
            )
            await session.flush()
    assert "row-level security" in str(exc_info.value)


async def test_invalid_tenant_context_fails_closed(app_engine: AsyncEngine) -> None:
    async with app_engine.connect() as conn, conn.begin():
        await conn.execute(text("SELECT set_config('app.tenant_id', '', true)"))
        count = await conn.scalar(text("SELECT count(*) FROM risk_management.users"))
    assert count == 0


async def test_tenant_sees_only_own_rows(session_factory: Factory) -> None:
    a, b, ids = await _two_tenants_with_risks(session_factory)
    async with tenant_transaction(session_factory, a.scope) as tx:
        tenants = (await tx.session.scalars(select(Tenant.id))).all()
        units = (await tx.session.scalars(select(OrganizationalUnit.id))).all()
        assert tenants == [a.scope.tenant_id]
        assert units == [ids["a_unit"]]
        # Manipuleret UUID fra tenant B – både repository-filter og RLS giver intet resultat.
        repo = TenantRepository(tx, Risk)
        assert await repo.get(ids["b_risk"]) is None
        assert await tx.session.get(Risk, ids["b_risk"]) is None
        assert (
            await tx.session.scalar(
                select(func.count()).select_from(Risk).where(Risk.tenant_id == b.scope.tenant_id)
            )
            == 0
        )
        registered = (
            await tx.session.execute(text("SELECT risk_id FROM v_owned_risk_register"))
        ).scalars()
        assert list(registered) == [ids["a_risk"]]


async def test_cross_tenant_update_affects_no_rows(session_factory: Factory) -> None:
    a, b, ids = await _two_tenants_with_risks(session_factory)
    async with tenant_transaction(session_factory, a.scope) as tx:
        result = await tx.session.execute(
            update(Risk)
            .where(Risk.id == ids["b_risk"])
            .values(title="Hijacked")
            .execution_options(synchronize_session=False)
        )
        assert result.rowcount == 0  # type: ignore[attr-defined]
    async with tenant_transaction(session_factory, b.scope) as tx:
        risk = await tx.session.get(Risk, ids["b_risk"])
        assert risk is not None and risk.title == "Same title"


async def test_writing_foreign_tenant_id_is_rejected_by_with_check(
    session_factory: Factory,
) -> None:
    a, b, _ = await _two_tenants_with_risks(session_factory)
    with pytest.raises(PersistencePermissionError):
        async with tenant_transaction(session_factory, a.scope) as tx:
            tx.session.add(
                User(
                    tenant_id=b.scope.tenant_id,
                    entra_tenant_id=uuid.uuid4(),
                    entra_object_id=uuid.uuid4(),
                    display_name="Smuggled",
                )
            )
            await tx.session.flush()


async def test_cross_tenant_reference_is_rejected(session_factory: Factory) -> None:
    """Sammensatte FK'er: rækker i tenant A kan ikke pege på rækker i tenant B."""
    a, b, ids = await _two_tenants_with_risks(session_factory)
    # Medlemskab i A's enhed for B's bruger → (tenant_id, user_id)-FK afviser.
    with pytest.raises(InvalidReferenceError):
        async with tenant_transaction(session_factory, a.scope) as tx:
            tx.session.add(
                UnitMembership(
                    tenant_id=a.scope.tenant_id,
                    unit_id=ids["a_unit"],
                    user_id=b.admin_user_id,
                    role=UnitRole.USER,
                    granted_by=a.admin_user_id,
                )
            )
            await tx.session.flush()
    # Risiko i A med B's enhed: assign_risk_business_id() finder ingen enhed i A (P0001),
    # og ellers ville (tenant_id, origin_unit_id)-FK'en afvise.
    with pytest.raises((BusinessRuleViolationError, InvalidReferenceError)):
        async with tenant_transaction(session_factory, a.scope) as tx:
            await add_draft_risk(tx, ids["b_unit"], a.admin_user_id)


async def test_repository_add_rejects_foreign_tenant(session_factory: Factory) -> None:
    a, b, _ = await _two_tenants_with_risks(session_factory)
    async with tenant_transaction(session_factory, a.scope) as tx:
        repo = TenantRepository(tx, User)
        with pytest.raises(ValueError, match="scope"):
            await repo.add(
                User(
                    tenant_id=b.scope.tenant_id,
                    entra_tenant_id=uuid.uuid4(),
                    entra_object_id=uuid.uuid4(),
                    display_name="X",
                )
            )


@pytest.mark.parametrize("outcome", ["commit", "rollback"])
async def test_tenant_context_does_not_leak_across_pooled_connections(
    test_database: MigratedDatabase, outcome: str
) -> None:
    engine = create_engine(test_database.app_url, pool_size=1, max_overflow=0)
    factory = create_session_factory(engine)
    try:
        a = await create_tenant(factory)
        backend_pids = set()
        try:
            async with tenant_transaction(factory, a.scope) as tx:
                backend_pids.add(await tx.session.scalar(text("SELECT pg_backend_pid()")))
                assert await tx.session.scalar(
                    text("SELECT current_setting('app.tenant_id', true)")
                ) == str(a.scope.tenant_id)
                if outcome == "rollback":
                    raise RuntimeError("abort")
        except RuntimeError:
            pass
        async with engine.connect() as conn:
            backend_pids.add(await conn.scalar(text("SELECT pg_backend_pid()")))
            leaked = await conn.scalar(text("SELECT current_setting('app.tenant_id', true)"))
            visible = await conn.scalar(text("SELECT count(*) FROM risk_management.tenants"))
        assert len(backend_pids) == 1  # samme fysiske forbindelse genbrugt
        assert leaked in (None, "")
        assert visible == 0
    finally:
        await engine.dispose()


async def test_runtime_role_cannot_modify_product_templates(session_factory: Factory) -> None:
    with pytest.raises(PersistencePermissionError):
        async with tenant_transaction(
            session_factory, (await create_tenant(session_factory)).scope
        ) as tx:
            await tx.session.execute(update(ProductTemplateVersion).values(name="Tampered"))
