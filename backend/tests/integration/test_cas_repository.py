"""ADR-0001 pkt. 4, 5 og 7: atomisk compare-and-swap på row_version."""

import asyncio
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.infrastructure.db.models import OrganizationalUnit, ProductTemplateVersion, Tenant
from app.infrastructure.db.repository import CasOutcome, CasResult, TenantRepository
from app.infrastructure.db.tenant_session import tenant_transaction
from tests.integration.factories import SeededTenant, add_unit, create_tenant

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

Factory = async_sessionmaker[AsyncSession]


async def _tenant_with_unit(factory: Factory) -> tuple[SeededTenant, uuid.UUID]:
    tenant = await create_tenant(factory)
    async with tenant_transaction(factory, tenant.scope) as tx:
        unit_id = await add_unit(tx, tenant.admin_user_id)
    return tenant, unit_id


async def _cas(
    factory: Factory, tenant: SeededTenant, unit_id: uuid.UUID, expected: int, name: str
) -> CasResult:
    async with tenant_transaction(factory, tenant.scope) as tx:
        return await TenantRepository(tx, OrganizationalUnit).update_if_version(
            unit_id, expected, {"name": name}
        )


async def test_update_with_matching_version_returns_new_version(session_factory: Factory) -> None:
    tenant, unit_id = await _tenant_with_unit(session_factory)
    assert await _cas(session_factory, tenant, unit_id, 1, "v2") == CasResult(CasOutcome.UPDATED, 2)
    assert await _cas(session_factory, tenant, unit_id, 2, "v3") == CasResult(CasOutcome.UPDATED, 3)


async def test_stale_version_is_mismatch_and_changes_nothing(session_factory: Factory) -> None:
    tenant, unit_id = await _tenant_with_unit(session_factory)
    await _cas(session_factory, tenant, unit_id, 1, "first")
    assert await _cas(session_factory, tenant, unit_id, 1, "stale") == CasResult(
        CasOutcome.VERSION_MISMATCH
    )
    async with tenant_transaction(session_factory, tenant.scope) as tx:
        unit = await TenantRepository(tx, OrganizationalUnit).get(unit_id)
        assert unit is not None and (unit.name, unit.row_version) == ("first", 2)


async def test_foreign_or_missing_id_is_not_found_not_mismatch(session_factory: Factory) -> None:
    a, _ = await _tenant_with_unit(session_factory)
    b, b_unit = await _tenant_with_unit(session_factory)
    # Korrekt version for B's enhed, men kaldt i A's scope → 404-semantik, ingen lækage.
    assert await _cas(session_factory, a, b_unit, 1, "x") == CasResult(CasOutcome.NOT_FOUND)
    assert await _cas(session_factory, a, uuid.uuid4(), 1, "x") == CasResult(CasOutcome.NOT_FOUND)
    async with tenant_transaction(session_factory, b.scope) as tx:
        unit = await TenantRepository(tx, OrganizationalUnit).get(b_unit)
        assert unit is not None and unit.row_version == 1


async def _wait_for_lock_waiter(owner_engine: AsyncEngine) -> None:
    """Vent (maks. 5 s) til en anden backend venter på en rækkelås."""
    async with asyncio.timeout(5.0), owner_engine.connect() as conn:
        while True:
            waiting = await conn.scalar(
                text(
                    "SELECT count(*) FROM pg_stat_activity "
                    "WHERE datname = current_database() AND wait_event_type = 'Lock'"
                )
            )
            await conn.rollback()
            if waiting:
                return
            await asyncio.sleep(0.02)


async def test_concurrent_updates_with_same_version_exactly_one_wins(
    session_factory: Factory, owner_engine: AsyncEngine
) -> None:
    tenant, unit_id = await _tenant_with_unit(session_factory)
    first_updated, release_first = asyncio.Event(), asyncio.Event()

    async def first() -> CasResult:
        async with tenant_transaction(session_factory, tenant.scope) as tx:
            result = await TenantRepository(tx, OrganizationalUnit).update_if_version(
                unit_id, 1, {"name": "first"}
            )
            first_updated.set()
            await release_first.wait()  # hold rækkelåsen til den anden venter
            return result

    async def second() -> CasResult:
        await first_updated.wait()
        return await _cas(session_factory, tenant, unit_id, 1, "second")

    async def referee() -> None:
        await first_updated.wait()
        await _wait_for_lock_waiter(owner_engine)
        release_first.set()

    results = await asyncio.gather(first(), second(), referee())
    assert results[0] == CasResult(CasOutcome.UPDATED, 2)
    assert results[1] == CasResult(CasOutcome.VERSION_MISMATCH)
    async with tenant_transaction(session_factory, tenant.scope) as tx:
        unit = await TenantRepository(tx, OrganizationalUnit).get(unit_id)
        assert unit is not None and (unit.name, unit.row_version) == ("first", 2)


async def test_cas_guards_protected_columns_and_bad_input(session_factory: Factory) -> None:
    tenant, unit_id = await _tenant_with_unit(session_factory)
    async with tenant_transaction(session_factory, tenant.scope) as tx:
        repo = TenantRepository(tx, OrganizationalUnit)
        for values in ({"tenant_id": uuid.uuid4()}, {"id": uuid.uuid4()}, {"row_version": 9}, {}):
            with pytest.raises(ValueError):
                await repo.update_if_version(unit_id, 1, values)
        with pytest.raises(ValueError):
            await repo.update_if_version(unit_id, 0, {"name": "x"})
        with pytest.raises(TypeError):
            TenantRepository(tx, ProductTemplateVersion)  # ikke tenantdata
        with pytest.raises(TypeError):
            TenantRepository(tx, Tenant)  # tenants har ingen tenant_id-kolonne
