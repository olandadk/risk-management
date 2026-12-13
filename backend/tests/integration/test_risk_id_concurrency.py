"""Gate B: Risk ID er unikt, fortløbende pr. enhed og concurrency-sikkert (RSK-020–RSK-025)."""

import asyncio
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.errors import ConflictError
from app.infrastructure.db.models import Risk, RiskOwnershipHistory, UnitRiskCounter
from app.infrastructure.db.tenant_session import tenant_transaction
from tests.integration.factories import SeededTenant, add_draft_risk, add_unit, create_tenant

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

Factory = async_sessionmaker[AsyncSession]
CONCURRENT = 20


async def _create_one(factory: Factory, tenant: SeededTenant, unit_id: uuid.UUID) -> str:
    async with tenant_transaction(factory, tenant.scope) as tx:
        risk = await add_draft_risk(tx, unit_id, tenant.admin_user_id)
        # Hold transaktionen åben kort, så de samtidige transaktioner overlapper.
        await asyncio.sleep(0.01)
        return risk.business_id


async def test_concurrent_drafts_get_distinct_sequential_ids(session_factory: Factory) -> None:
    tenant = await create_tenant(session_factory)
    async with tenant_transaction(session_factory, tenant.scope) as tx:
        unit_id = await add_unit(tx, tenant.admin_user_id, code="STEP2")

    ids = await asyncio.gather(
        *(_create_one(session_factory, tenant, unit_id) for _ in range(CONCURRENT))
    )
    assert sorted(ids) == [f"STEP2-{n:03d}" for n in range(1, CONCURRENT + 1)]

    async with tenant_transaction(session_factory, tenant.scope) as tx:
        counter = await tx.session.get(UnitRiskCounter, (tenant.scope.tenant_id, unit_id))
        assert counter is not None and counter.next_number == CONCURRENT + 1


async def test_counters_are_independent_per_unit_and_tenant(session_factory: Factory) -> None:
    a = await create_tenant(session_factory)
    b = await create_tenant(session_factory)
    results = {}
    for name, tenant in (("a", a), ("b", b)):
        async with tenant_transaction(session_factory, tenant.scope) as tx:
            u1 = await add_unit(tx, tenant.admin_user_id, code="DCR")
            u2 = await add_unit(tx, tenant.admin_user_id, code="STEP2")
            first = await add_draft_risk(tx, u1, tenant.admin_user_id)
            second = await add_draft_risk(tx, u1, tenant.admin_user_id)
            other = await add_draft_risk(tx, u2, tenant.admin_user_id)
            results[name] = (first.business_id, second.business_id, other.business_id)
    # Samme enhedskode i to tenants giver samme Risk ID – unikt pr. tenant (RSK-024).
    assert results["a"] == results["b"] == ("DCR-001", "DCR-002", "STEP2-001")


async def test_risk_id_is_kept_on_owner_change_and_never_reused(session_factory: Factory) -> None:
    tenant = await create_tenant(session_factory)
    user = tenant.admin_user_id
    async with tenant_transaction(session_factory, tenant.scope) as tx:
        origin = await add_unit(tx, user, code="ORIGIN")
        target = await add_unit(tx, user, code="TARGET")
        moved = await add_draft_risk(tx, origin, user)
        deleted = await add_draft_risk(tx, origin, user)

    async with tenant_transaction(session_factory, tenant.scope) as tx:
        await tx.session.execute(
            update(Risk)
            .where(Risk.id == moved.id)
            .values(owner_unit_id=target)
            .execution_options(synchronize_session=False)
        )
        await tx.session.execute(
            update(Risk)
            .where(Risk.id == deleted.id)
            .values(deleted_at=datetime.now(UTC), deleted_by=user)
            .execution_options(synchronize_session=False)
        )

    async with tenant_transaction(session_factory, tenant.scope) as tx:
        after_move = await tx.session.get(Risk, moved.id)
        assert after_move is not None
        assert (after_move.business_id, after_move.owner_unit_id) == ("ORIGIN-001", target)
        ownership = (
            await tx.session.execute(
                select(
                    RiskOwnershipHistory.from_owner_unit_id, RiskOwnershipHistory.to_owner_unit_id
                )
                .where(RiskOwnershipHistory.risk_id == moved.id)
                .order_by(RiskOwnershipHistory.id)
            )
        ).all()
        assert [tuple(row) for row in ownership] == [(None, origin), (origin, target)]
        # Ny risiko i oprindelsesenheden fortsætter tælleren – ORIGIN-002 (soft-deleted)
        # genbruges ikke; i målenheden begynder den egen tæller.
        assert (await add_draft_risk(tx, origin, user)).business_id == "ORIGIN-003"
        assert (await add_draft_risk(tx, target, user)).business_id == "TARGET-001"


async def test_explicit_duplicate_business_id_is_rejected(session_factory: Factory) -> None:
    tenant = await create_tenant(session_factory)
    async with tenant_transaction(session_factory, tenant.scope) as tx:
        unit = await add_unit(tx, tenant.admin_user_id, code="DUP")
        await add_draft_risk(tx, unit, tenant.admin_user_id)
    with pytest.raises(ConflictError):
        async with tenant_transaction(session_factory, tenant.scope) as tx:
            tx.session.add(
                Risk(
                    tenant_id=tenant.scope.tenant_id,
                    business_id="DUP-001",
                    origin_unit_id=unit,
                    owner_unit_id=unit,
                    title="Duplicate",
                    created_by=tenant.admin_user_id,
                    updated_by=tenant.admin_user_id,
                )
            )
            await tx.session.flush()


async def _set_next_number(
    factory: Factory, tenant: SeededTenant, unit_id: uuid.UUID, n: int
) -> None:
    async with tenant_transaction(factory, tenant.scope) as tx:
        await tx.session.execute(
            update(UnitRiskCounter)
            .where(
                UnitRiskCounter.tenant_id == tenant.scope.tenant_id,
                UnitRiskCounter.unit_id == unit_id,
            )
            .values(next_number=n)
        )


async def test_unit_can_create_risk_number_1000_and_beyond(session_factory: Factory) -> None:
    """F12-11 (CR-2026-12-13-fase12-security-release, migration 0007): `lpad(…, 3, …)` afkortede
    nr. 1000 til `-100` og gav unik-brud. Nu bevares 001–999 med 3 cifre, og 1000+ afkortes ikke."""
    tenant = await create_tenant(session_factory)
    async with tenant_transaction(session_factory, tenant.scope) as tx:
        unit_id = await add_unit(tx, tenant.admin_user_id, code="BIG")
        first = (await add_draft_risk(tx, unit_id, tenant.admin_user_id)).business_id

    created = [first]
    for start, count in ((100, 1), (998, 4), (9_999, 2)):
        await _set_next_number(session_factory, tenant, unit_id, start)
        for _ in range(count):
            async with tenant_transaction(session_factory, tenant.scope) as tx:
                risk = await add_draft_risk(tx, unit_id, tenant.admin_user_id)
                created.append(risk.business_id)

    assert created == [
        "BIG-001",
        "BIG-100",
        "BIG-998",
        "BIG-999",
        "BIG-1000",
        "BIG-1001",
        "BIG-9999",
        "BIG-10000",
    ]
    async with tenant_transaction(session_factory, tenant.scope) as tx:
        stored = (
            await tx.session.scalars(select(Risk.business_id).where(Risk.owner_unit_id == unit_id))
        ).all()
    assert sorted(stored) == sorted(created) and len(set(stored)) == len(created)
