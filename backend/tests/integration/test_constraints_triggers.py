"""Gate B: centrale constraints og triggers i 02-database-schema.sql på PostgreSQL 15+.

Alle forretningsskrivninger sker som runtime-rollen risk_app i en tenant-transaktion, så
fejl oversættes til domænefejl.
"""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.domain.errors import (
    BusinessRuleViolationError,
    ConflictError,
    ConstraintViolationError,
    DomainError,
    ImmutableRecordError,
    PersistencePermissionError,
)
from app.infrastructure.database import create_session_factory
from app.infrastructure.db.enums import (
    AssessmentType,
    FollowUpType,
    MatrixVersionStatus,
    RiskStatus,
    RiskZone,
    UnitRole,
    UnitType,
)
from app.infrastructure.db.models import (
    AuditEvent,
    FollowUpEntry,
    MatrixCell,
    MatrixLevelLabel,
    MatrixVersion,
    OrganizationalUnit,
    Risk,
    RiskAssessment,
    RiskAssessmentValue,
    RiskObjective,
    RiskStatusHistory,
    RiskUnitLink,
    UnitMembership,
)
from app.infrastructure.db.tenant_session import TenantSession, tenant_transaction
from tests.integration.factories import (
    RiskWorld,
    add_assessment,
    add_draft_risk,
    add_matrix_version,
    add_unit,
    add_user,
    create_tenant,
    create_world,
)

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

Factory = async_sessionmaker[AsyncSession]


async def _activate(tx: TenantSession, world: RiskWorld, risk: Risk) -> None:
    risk.risk_objective_id = world.objective_id
    risk.risk_category_id = world.category_id
    risk.cause = "Cause"
    risk.consequence = "Consequence"
    risk.status = RiskStatus.OPEN
    await tx.session.flush()


async def _active_risk(factory: Factory, world: RiskWorld) -> tuple[uuid.UUID, uuid.UUID]:
    user = world.tenant.admin_user_id
    async with tenant_transaction(factory, world.tenant.scope) as tx:
        risk = await add_draft_risk(tx, world.unit_id, user)
        assessment = await add_assessment(tx, risk.id, world.unit_id, world.matrix_version_id, user)
        await _activate(tx, world, risk)
        return risk.id, assessment.id


# ---------------------------------------------------------------------------
# Organisation
# ---------------------------------------------------------------------------


async def test_unit_code_unique_per_tenant_but_reusable_across_tenants(
    session_factory: Factory,
) -> None:
    a = await create_tenant(session_factory)
    b = await create_tenant(session_factory)
    for tenant in (a, b):
        async with tenant_transaction(session_factory, tenant.scope) as tx:
            await add_unit(tx, tenant.admin_user_id, code="STEP2")
    with pytest.raises(ConflictError):
        async with tenant_transaction(session_factory, a.scope) as tx:
            await add_unit(tx, a.admin_user_id, code="STEP2")


async def test_program_cannot_have_parent_and_parent_must_be_program(
    session_factory: Factory,
) -> None:
    tenant = await create_tenant(session_factory)
    async with tenant_transaction(session_factory, tenant.scope) as tx:
        program = await add_unit(tx, tenant.admin_user_id, unit_type=UnitType.PROGRAM)
        project = await add_unit(tx, tenant.admin_user_id, parent_program_id=program)
        standalone = await add_unit(tx, tenant.admin_user_id)  # ORG-010/011: valgfri relation
    assert project and standalone
    for unit_type, parent in ((UnitType.PROGRAM, program), (UnitType.PROJECT, project)):
        with pytest.raises(DomainError):
            async with tenant_transaction(session_factory, tenant.scope) as tx:
                await add_unit(
                    tx, tenant.admin_user_id, unit_type=unit_type, parent_program_id=parent
                )


async def test_primary_admin_must_be_unit_admin_at_commit(session_factory: Factory) -> None:
    tenant = await create_tenant(session_factory)
    with pytest.raises(BusinessRuleViolationError):
        async with tenant_transaction(session_factory, tenant.scope) as tx:
            unit = OrganizationalUnit(
                tenant_id=tenant.scope.tenant_id,
                unit_type=UnitType.PROJECT,
                code="NOADMIN",
                name="No admin",
                primary_admin_user_id=tenant.admin_user_id,
                created_by=tenant.admin_user_id,
                updated_by=tenant.admin_user_id,
            )
            tx.session.add(unit)
            await tx.session.flush()
            tx.session.add(
                UnitMembership(
                    tenant_id=tenant.scope.tenant_id,
                    unit_id=unit.id,
                    user_id=tenant.admin_user_id,
                    role=UnitRole.USER,
                    granted_by=tenant.admin_user_id,
                )
            )


# ---------------------------------------------------------------------------
# Matrix (F-015)
# ---------------------------------------------------------------------------


async def test_runtime_role_can_write_draft_matrix_components(session_factory: Factory) -> None:
    """F2-05 (CR-2026-12-12-fase2-matrix-trigger): celler og labels kan skrives på en kladde."""
    tenant = await create_tenant(session_factory)
    async with tenant_transaction(session_factory, tenant.scope) as tx:
        _, version_id = await add_matrix_version(tx, tenant.admin_user_id, publish=False)
        cells = await tx.session.scalar(
            select(func.count())
            .select_from(MatrixCell)
            .where(MatrixCell.matrix_version_id == version_id)
        )
        labels = await tx.session.scalar(
            select(func.count())
            .select_from(MatrixLevelLabel)
            .where(MatrixLevelLabel.matrix_version_id == version_id)
        )
        assert (cells, labels) == (25, 10)
        # Kladdens komponenter må stadig ændres og slettes, før versionen publiceres.
        await tx.session.execute(
            update(MatrixCell)
            .where(MatrixCell.matrix_version_id == version_id, MatrixCell.probability == 1)
            .values(zone=RiskZone.GREEN)
            .execution_options(synchronize_session=False)
        )
        await tx.session.execute(
            delete(MatrixLevelLabel)
            .where(MatrixLevelLabel.matrix_version_id == version_id)
            .execution_options(synchronize_session=False)
        )


@pytest.mark.parametrize(("cells", "labels"), [(24, 10), (25, 9), (0, 0)])
async def test_publish_requires_25_cells_and_10_labels(
    session_factory: Factory, cells: int, labels: int
) -> None:
    tenant = await create_tenant(session_factory)
    with pytest.raises(BusinessRuleViolationError):
        async with tenant_transaction(session_factory, tenant.scope) as tx:
            await add_matrix_version(tx, tenant.admin_user_id, cells=cells, labels=labels)


async def test_published_matrix_and_components_are_immutable(session_factory: Factory) -> None:
    world = await create_world(session_factory)
    version_id, scope = world.matrix_version_id, world.tenant.scope
    async with tenant_transaction(session_factory, scope) as tx:
        version = await tx.session.get(MatrixVersion, version_id)
        assert version is not None
        assert version.status is MatrixVersionStatus.PUBLISHED
        assert version.published_at is not None

    mutations = [
        update(MatrixVersion).where(MatrixVersion.id == version_id).values(change_note="x"),
        delete(MatrixVersion).where(MatrixVersion.id == version_id),
        update(MatrixCell)
        .where(MatrixCell.matrix_version_id == version_id)
        .values(zone=RiskZone.GREEN),
        delete(MatrixCell).where(MatrixCell.matrix_version_id == version_id),
        delete(MatrixLevelLabel).where(MatrixLevelLabel.matrix_version_id == version_id),
    ]
    for statement in mutations:
        with pytest.raises(BusinessRuleViolationError):
            async with tenant_transaction(session_factory, scope) as tx:
                await tx.session.execute(statement.execution_options(synchronize_session=False))


# ---------------------------------------------------------------------------
# Vurderinger: zone fra matrixcelle, snapshot og immutability
# ---------------------------------------------------------------------------


async def _cell_zone(tx: TenantSession, version_id: uuid.UUID, p: int, i: int) -> RiskZone:
    zone = await tx.session.scalar(
        select(MatrixCell.zone).where(
            MatrixCell.matrix_version_id == version_id,
            MatrixCell.probability == p,
            MatrixCell.impact == i,
        )
    )
    assert zone is not None
    return zone


async def test_assessment_score_and_zone_come_from_matrix_cell(session_factory: Factory) -> None:
    world = await create_world(session_factory)
    user = world.tenant.admin_user_id
    async with tenant_transaction(session_factory, world.tenant.scope) as tx:
        risk = await add_draft_risk(tx, world.unit_id, user)
        assessment = await add_assessment(
            tx, risk.id, world.unit_id, world.matrix_version_id, user, inherent=(5, 4)
        )
        assert assessment.version_no == 1
        values = {
            v.assessment_type: v
            for v in await tx.session.scalars(
                select(RiskAssessmentValue).where(
                    RiskAssessmentValue.assessment_id == assessment.id
                )
            )
        }
        inherent = values[AssessmentType.INHERENT]
        assert (inherent.score, inherent.zone) == (
            20,
            await _cell_zone(tx, world.matrix_version_id, 5, 4),
        )
        residual = values[AssessmentType.RESIDUAL]
        assert residual.score == 6


async def test_new_matrix_does_not_change_saved_zone(session_factory: Factory) -> None:
    world = await create_world(session_factory)
    user, scope = world.tenant.admin_user_id, world.tenant.scope
    async with tenant_transaction(session_factory, scope) as tx:
        risk = await add_draft_risk(tx, world.unit_id, user)
        old = await add_assessment(tx, risk.id, world.unit_id, world.matrix_version_id, user)
        old_zone = await _cell_zone(tx, world.matrix_version_id, 4, 4)

    new_zone = RiskZone.GREEN if old_zone is not RiskZone.GREEN else RiskZone.RED
    async with tenant_transaction(session_factory, scope) as tx:
        _, v2 = await add_matrix_version(
            tx,
            user,
            configuration_id=world.configuration_id,
            version_no=2,
            zone_override={(4, 4): new_zone.value},
        )

    async with tenant_transaction(session_factory, scope) as tx:
        saved = await tx.session.scalar(
            select(RiskAssessmentValue.zone).where(
                RiskAssessmentValue.assessment_id == old.id,
                RiskAssessmentValue.assessment_type == AssessmentType.INHERENT,
            )
        )
        assert saved == old_zone  # historisk snapshot uændret
        current = (
            await tx.session.execute(
                text(
                    "SELECT zone, current_zone, current_matrix_version_id "
                    "FROM v_current_risk_assessment_values "
                    "WHERE risk_id = :r AND assessment_type = 'inherent'"
                ),
                {"r": risk.id},
            )
        ).one()
        assert (current.zone, current.current_zone, current.current_matrix_version_id) == (
            old_zone.value,
            new_zone.value,
            v2,
        )
        new = await add_assessment(tx, risk.id, world.unit_id, v2, user)
        assert new.version_no == 2

    # En ny vurdering skal bruge den aktuelt gældende matrixversion.
    with pytest.raises(BusinessRuleViolationError):
        async with tenant_transaction(session_factory, scope) as tx:
            await add_assessment(tx, risk.id, world.unit_id, world.matrix_version_id, user)


async def test_incomplete_assessment_is_rejected_at_commit(session_factory: Factory) -> None:
    world = await create_world(session_factory)
    user = world.tenant.admin_user_id
    with pytest.raises(BusinessRuleViolationError):
        async with tenant_transaction(session_factory, world.tenant.scope) as tx:
            risk = await add_draft_risk(tx, world.unit_id, user)
            tx.session.add(
                RiskAssessment(
                    tenant_id=world.tenant.scope.tenant_id,
                    risk_id=risk.id,
                    unit_id=world.unit_id,
                    matrix_version_id=world.matrix_version_id,
                    assessed_by=user,
                )
            )
            await tx.session.flush()  # ingen Inherent/Residual-værdier


@pytest.mark.parametrize(
    "statement_factory",
    [
        lambda aid: update(RiskAssessment).where(RiskAssessment.id == aid).values(version_no=9),
        lambda aid: delete(RiskAssessment).where(RiskAssessment.id == aid),
        lambda aid: update(RiskAssessmentValue)
        .where(RiskAssessmentValue.assessment_id == aid)
        .values(rationale="rewritten"),
        lambda aid: delete(RiskAssessmentValue).where(RiskAssessmentValue.assessment_id == aid),
        lambda aid: update(RiskStatusHistory).values(reason="rewritten"),
        lambda aid: delete(RiskStatusHistory),
    ],
    ids=[
        "assessment-update",
        "assessment-delete",
        "value-update",
        "value-delete",
        "status-history-update",
        "status-history-delete",
    ],
)
async def test_saved_assessments_and_history_are_append_only(
    session_factory: Factory,
    owner_engine: AsyncEngine,
    statement_factory: object,
) -> None:
    world = await create_world(session_factory)
    _, assessment_id = await _active_risk(session_factory, world)
    statement = statement_factory(assessment_id)  # type: ignore[operator]
    # Runtime-rollen mangler UPDATE/DELETE-privilegiet (02b) ...
    with pytest.raises(PersistencePermissionError):
        async with tenant_transaction(session_factory, world.tenant.scope) as tx:
            await tx.session.execute(statement.execution_options(synchronize_session=False))
    # ... og selv tabelejeren stoppes af prevent_row_mutation()-triggeren.
    with pytest.raises(ImmutableRecordError):
        async with tenant_transaction(
            create_session_factory(owner_engine), world.tenant.scope
        ) as tx:
            await tx.session.execute(statement.execution_options(synchronize_session=False))


async def test_audit_and_follow_up_are_append_only(session_factory: Factory) -> None:
    world = await create_world(session_factory)
    user, scope = world.tenant.admin_user_id, world.tenant.scope
    async with tenant_transaction(session_factory, scope) as tx:
        risk = await add_draft_risk(tx, world.unit_id, user)
        tx.session.add(
            AuditEvent(
                tenant_id=scope.tenant_id,
                actor_user_id=user,
                action_type="risk.created",
                object_type="risk",
                object_id=risk.id,
            )
        )
        tx.session.add(
            FollowUpEntry(
                tenant_id=scope.tenant_id,
                risk_id=risk.id,
                entry_type=FollowUpType.COMMENT,
                body="Note",
                created_by=user,
            )
        )
    for statement in (
        update(AuditEvent).values(action_type="tampered"),
        delete(AuditEvent),
        update(FollowUpEntry).values(body="tampered"),
        delete(FollowUpEntry),
    ):
        with pytest.raises(PersistencePermissionError):
            async with tenant_transaction(session_factory, scope) as tx:
                await tx.session.execute(statement.execution_options(synchronize_session=False))


async def test_catalog_rows_cannot_be_deleted_only_deactivated(session_factory: Factory) -> None:
    world = await create_world(session_factory)
    with pytest.raises(ImmutableRecordError):
        async with tenant_transaction(session_factory, world.tenant.scope) as tx:
            await tx.session.execute(
                delete(RiskObjective).where(RiskObjective.id == world.objective_id)
            )
    async with tenant_transaction(session_factory, world.tenant.scope) as tx:
        objective = await tx.session.get(RiskObjective, world.objective_id)
        assert objective is not None
        objective.is_active = False
        await tx.session.flush()
        assert objective.row_version == 2


# ---------------------------------------------------------------------------
# Risikolivscyklus på databaseniveau
# ---------------------------------------------------------------------------


async def test_activation_requires_saved_owner_assessment(session_factory: Factory) -> None:
    world = await create_world(session_factory)
    user = world.tenant.admin_user_id
    with pytest.raises(BusinessRuleViolationError):
        async with tenant_transaction(session_factory, world.tenant.scope) as tx:
            risk = await add_draft_risk(tx, world.unit_id, user)
            await _activate(tx, world, risk)

    # Manglende Objective/kategori/årsag/konsekvens: validate_risk_write() (P0001) eller
    # ck_risk_activation_fields afviser – trigger kører før CHECK.
    with pytest.raises((BusinessRuleViolationError, ConstraintViolationError)):
        async with tenant_transaction(session_factory, world.tenant.scope) as tx:
            risk = await add_draft_risk(tx, world.unit_id, user)
            await add_assessment(tx, risk.id, world.unit_id, world.matrix_version_id, user)
            risk.status = RiskStatus.OPEN
            await tx.session.flush()

    risk_id, _ = await _active_risk(session_factory, world)
    async with tenant_transaction(session_factory, world.tenant.scope) as tx:
        history = (
            await tx.session.execute(
                select(RiskStatusHistory.from_status, RiskStatusHistory.to_status)
                .where(RiskStatusHistory.risk_id == risk_id)
                .order_by(RiskStatusHistory.id)
            )
        ).all()
    assert [tuple(h) for h in history] == [
        (None, RiskStatus.DRAFT),
        (RiskStatus.DRAFT, RiskStatus.OPEN),
    ]


async def test_close_requires_reason_and_reopen_only_to_open(session_factory: Factory) -> None:
    world = await create_world(session_factory)
    risk_id, _ = await _active_risk(session_factory, world)
    scope = world.tenant.scope

    with pytest.raises(DomainError):
        async with tenant_transaction(session_factory, scope) as tx:
            risk = await tx.session.get(Risk, risk_id)
            assert risk is not None
            risk.status = RiskStatus.CLOSED
            await tx.session.flush()

    async with tenant_transaction(session_factory, scope) as tx:
        risk = await tx.session.get(Risk, risk_id)
        assert risk is not None
        risk.status, risk.closure_reason = RiskStatus.CLOSED, "Mitigated permanently"
        await tx.session.flush()
        assert risk.closed_at is not None and risk.closed_by == world.tenant.admin_user_id

    with pytest.raises(BusinessRuleViolationError):
        async with tenant_transaction(session_factory, scope) as tx:
            risk = await tx.session.get(Risk, risk_id)
            assert risk is not None
            risk.status = RiskStatus.MITIGATING
            await tx.session.flush()

    async with tenant_transaction(session_factory, scope) as tx:
        risk = await tx.session.get(Risk, risk_id)
        assert risk is not None
        risk.status = RiskStatus.OPEN
        await tx.session.flush()
        assert (risk.closed_at, risk.closed_by, risk.closure_reason) == (None, None, None)


async def test_business_id_and_origin_unit_are_immutable(session_factory: Factory) -> None:
    world = await create_world(session_factory)
    async with tenant_transaction(session_factory, world.tenant.scope) as tx:
        risk = await add_draft_risk(tx, world.unit_id, world.tenant.admin_user_id)
    for values in ({"business_id": "HACK-001"}, {"origin_unit_id": uuid.uuid4()}):
        with pytest.raises(BusinessRuleViolationError):
            async with tenant_transaction(session_factory, world.tenant.scope) as tx:
                await tx.session.execute(
                    update(Risk)
                    .where(Risk.id == risk.id)
                    .values(**values)
                    .execution_options(synchronize_session=False)
                )


async def test_soft_delete_preserves_relations_and_history(session_factory: Factory) -> None:
    world = await create_world(session_factory)
    user, scope = world.tenant.admin_user_id, world.tenant.scope
    risk_id, assessment_id = await _active_risk(session_factory, world)
    async with tenant_transaction(session_factory, scope) as tx:
        other_unit = await add_unit(tx, user)
        tx.session.add(
            RiskUnitLink(
                tenant_id=scope.tenant_id, risk_id=risk_id, unit_id=other_unit, linked_by=user
            )
        )
        await tx.session.flush()
        before = await tx.session.scalar(
            text("SELECT count(*) FROM v_linked_risk_register WHERE risk_id = :r"), {"r": risk_id}
        )
        assert before == 1
        risk = await tx.session.get(Risk, risk_id)
        assert risk is not None
        risk.deleted_at, risk.deleted_by = datetime.now(UTC), user
        await tx.session.flush()

    async with tenant_transaction(session_factory, scope) as tx:
        risk = await tx.session.get(Risk, risk_id)
        assert risk is not None and risk.status is RiskStatus.OPEN  # soft delete er ikke status
        for view in ("v_owned_risk_register", "v_linked_risk_register"):
            count = await tx.session.scalar(
                text(f"SELECT count(*) FROM {view} WHERE risk_id = :r"),
                {"r": risk_id},
            )
            assert count == 0, view
        assert await tx.session.get(RiskAssessment, assessment_id) is not None
        assert await tx.session.scalar(
            select(RiskUnitLink.id).where(RiskUnitLink.risk_id == risk_id)
        )
        assert (
            len(
                (
                    await tx.session.scalars(
                        select(RiskStatusHistory.id).where(RiskStatusHistory.risk_id == risk_id)
                    )
                ).all()
            )
            == 2
        )

    # Gendannelse bevarer status og relationer.
    async with tenant_transaction(session_factory, scope) as tx:
        risk = await tx.session.get(Risk, risk_id)
        assert risk is not None
        risk.deleted_at, risk.deleted_by = None, None
        await tx.session.flush()
        assert (
            await tx.session.scalar(
                text("SELECT status FROM v_owned_risk_register WHERE risk_id = :r"), {"r": risk_id}
            )
            == "open"
        )

    with pytest.raises(ConstraintViolationError):  # ck_risk_soft_delete_fields
        async with tenant_transaction(session_factory, scope) as tx:
            risk = await tx.session.get(Risk, risk_id)
            assert risk is not None
            risk.deleted_at = datetime.now(UTC)
            await tx.session.flush()


async def test_row_version_and_updated_at_are_maintained_by_triggers(
    session_factory: Factory,
) -> None:
    tenant = await create_tenant(session_factory)
    async with tenant_transaction(session_factory, tenant.scope) as tx:
        unit_id = await add_unit(tx, tenant.admin_user_id)
        member = await add_user(tx)
    async with tenant_transaction(session_factory, tenant.scope) as tx:
        unit = await tx.session.get(OrganizationalUnit, unit_id)
        assert unit is not None and unit.row_version == 1
        created_updated_at = unit.updated_at
        unit.name = "Renamed"
        await tx.session.flush()
        assert unit.row_version == 2
        assert unit.updated_at >= created_updated_at
        # En klientangivet row_version ignoreres; triggeren sætter altid OLD + 1.
        forced = await tx.session.scalar(
            update(OrganizationalUnit)
            .where(OrganizationalUnit.id == unit_id)
            .values(row_version=99)
            .returning(OrganizationalUnit.row_version)
            .execution_options(synchronize_session=False)
        )
        assert forced == 3
        assert member
