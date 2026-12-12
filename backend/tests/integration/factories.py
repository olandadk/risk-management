"""Testdata via runtime-rollen (risk_app) og tenant-transaktioner.

Matrixfarver kopieres fra produktskabelonen i databasen – aldrig hårdkodede intervaller.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.tenant_scope import TenantScope
from app.infrastructure.db.enums import (
    AssessmentType,
    MatrixVersionStatus,
    TenantRole,
    UnitRole,
    UnitType,
)
from app.infrastructure.db.models import (
    MatrixCell,
    MatrixConfiguration,
    MatrixLevelLabel,
    MatrixVersion,
    OrganizationalUnit,
    ProductTemplateLevelLabel,
    ProductTemplateMatrixCell,
    ProductTemplateVersion,
    Risk,
    RiskAssessment,
    RiskAssessmentValue,
    RiskCategory,
    RiskObjective,
    Tenant,
    TenantUserRole,
    UnitMembership,
    User,
)
from app.infrastructure.db.tenant_session import TenantSession, tenant_transaction

Factory = async_sessionmaker[AsyncSession]


@dataclass(frozen=True)
class SeededTenant:
    scope: TenantScope
    admin_user_id: uuid.UUID
    entra_tenant_id: uuid.UUID
    admin_object_id: uuid.UUID


def _code(prefix: str) -> str:
    return f"{prefix}{uuid.uuid4().hex[:6].upper()}"


async def create_tenant(
    factory: Factory, *, name: str = "Tenant", code: str | None = None
) -> SeededTenant:
    tenant_id, user_id = uuid.uuid4(), uuid.uuid4()
    entra_tid, entra_oid = uuid.uuid4(), uuid.uuid4()
    scope = TenantScope(tenant_id)
    async with tenant_transaction(factory, scope) as tx:
        tx.session.add(Tenant(id=tenant_id, code=code or _code("T"), name=name))
        await tx.session.flush()
        tx.session.add(
            User(
                id=user_id,
                tenant_id=tenant_id,
                entra_tenant_id=entra_tid,
                entra_object_id=entra_oid,
                display_name="Admin",
            )
        )
        await tx.session.flush()
        tx.session.add(
            TenantUserRole(tenant_id=tenant_id, user_id=user_id, role=TenantRole.TENANT_ADMIN)
        )
    return SeededTenant(scope, user_id, entra_tid, entra_oid)


async def add_user(tx: TenantSession, *, entra_tenant_id: uuid.UUID | None = None) -> uuid.UUID:
    user = User(
        tenant_id=tx.scope.tenant_id,
        entra_tenant_id=entra_tenant_id or uuid.uuid4(),
        entra_object_id=uuid.uuid4(),
        display_name="User",
    )
    tx.session.add(user)
    await tx.session.flush()
    return user.id


async def add_unit(
    tx: TenantSession,
    admin_user_id: uuid.UUID,
    *,
    code: str | None = None,
    unit_type: UnitType = UnitType.PROJECT,
    parent_program_id: uuid.UUID | None = None,
) -> uuid.UUID:
    unit = OrganizationalUnit(
        tenant_id=tx.scope.tenant_id,
        unit_type=unit_type,
        parent_program_id=parent_program_id,
        code=code or _code("U"),
        name="Unit",
        primary_admin_user_id=admin_user_id,
        created_by=admin_user_id,
        updated_by=admin_user_id,
    )
    tx.session.add(unit)
    await tx.session.flush()
    tx.session.add(
        UnitMembership(
            tenant_id=tx.scope.tenant_id,
            unit_id=unit.id,
            user_id=admin_user_id,
            role=UnitRole.UNIT_ADMIN,
            granted_by=admin_user_id,
        )
    )
    await tx.session.flush()
    return unit.id


async def add_catalogs(tx: TenantSession, user_id: uuid.UUID) -> tuple[uuid.UUID, uuid.UUID]:
    objective = RiskObjective(
        tenant_id=tx.scope.tenant_id,
        name=f"Objective {uuid.uuid4().hex[:6]}",
        created_by=user_id,
        updated_by=user_id,
    )
    category = RiskCategory(
        tenant_id=tx.scope.tenant_id,
        name=f"Category {uuid.uuid4().hex[:6]}",
        created_by=user_id,
        updated_by=user_id,
    )
    tx.session.add_all([objective, category])
    await tx.session.flush()
    return objective.id, category.id


async def add_matrix_version(
    tx: TenantSession,
    user_id: uuid.UUID,
    *,
    configuration_id: uuid.UUID | None = None,
    unit_id: uuid.UUID | None = None,
    version_no: int = 1,
    cells: int = 25,
    labels: int = 10,
    publish: bool = True,
    zone_override: dict[tuple[int, int], str] | None = None,
) -> tuple[uuid.UUID, uuid.UUID]:
    """Opret (og publicér) en matrixversion ud fra produktskabelon v1 i databasen."""
    session = tx.session
    if configuration_id is None:
        config = MatrixConfiguration(
            tenant_id=tx.scope.tenant_id,
            unit_id=unit_id,
            name="Matrix",
            created_by=user_id,
            updated_by=user_id,
        )
        session.add(config)
        await session.flush()
        configuration_id = config.id
    version = MatrixVersion(
        tenant_id=tx.scope.tenant_id,
        configuration_id=configuration_id,
        version_no=version_no,
        created_by=user_id,
    )
    session.add(version)
    await session.flush()

    template_id = await session.scalar(
        select(ProductTemplateVersion.id).where(ProductTemplateVersion.version_no == 1)
    )
    template_cells = (
        await session.scalars(
            select(ProductTemplateMatrixCell)
            .where(ProductTemplateMatrixCell.template_version_id == template_id)
            .order_by(ProductTemplateMatrixCell.probability, ProductTemplateMatrixCell.impact)
        )
    ).all()
    template_labels = (
        await session.scalars(
            select(ProductTemplateLevelLabel).where(
                ProductTemplateLevelLabel.template_version_id == template_id
            )
        )
    ).all()
    for cell in template_cells[:cells]:
        zone = (zone_override or {}).get((cell.probability, cell.impact), cell.zone)
        session.add(
            MatrixCell(
                tenant_id=tx.scope.tenant_id,
                matrix_version_id=version.id,
                probability=cell.probability,
                impact=cell.impact,
                zone=zone,
            )
        )
    for label in template_labels[:labels]:
        session.add(
            MatrixLevelLabel(
                tenant_id=tx.scope.tenant_id,
                matrix_version_id=version.id,
                dimension=label.dimension,
                level=label.level,
                label_da=label.label_da,
                label_en=label.label_en,
            )
        )
    await session.flush()
    if publish:
        version.status = MatrixVersionStatus.PUBLISHED
        version.published_by = user_id
        await session.flush()
    return configuration_id, version.id


async def add_draft_risk(
    tx: TenantSession, unit_id: uuid.UUID, user_id: uuid.UUID, *, title: str = "Risk"
) -> Risk:
    risk = Risk(
        tenant_id=tx.scope.tenant_id,
        origin_unit_id=unit_id,
        owner_unit_id=unit_id,
        title=title,
        risk_event="Preliminary event",
        created_by=user_id,
        updated_by=user_id,
    )
    tx.session.add(risk)
    await tx.session.flush()
    return risk


async def add_assessment(
    tx: TenantSession,
    risk_id: uuid.UUID,
    unit_id: uuid.UUID,
    matrix_version_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    inherent: tuple[int, int] = (4, 4),
    residual: tuple[int, int] = (2, 3),
) -> RiskAssessment:
    assessment = RiskAssessment(
        tenant_id=tx.scope.tenant_id,
        risk_id=risk_id,
        unit_id=unit_id,
        matrix_version_id=matrix_version_id,
        assessed_by=user_id,
    )
    tx.session.add(assessment)
    await tx.session.flush()
    for kind, (p, i) in ((AssessmentType.INHERENT, inherent), (AssessmentType.RESIDUAL, residual)):
        tx.session.add(
            RiskAssessmentValue(
                tenant_id=tx.scope.tenant_id,
                assessment_id=assessment.id,
                assessment_type=kind,
                probability=p,
                impact=i,
                rationale="Rationale",
            )
        )
    await tx.session.flush()
    return assessment


@dataclass(frozen=True)
class RiskWorld:
    tenant: SeededTenant
    unit_id: uuid.UUID
    objective_id: uuid.UUID
    category_id: uuid.UUID
    configuration_id: uuid.UUID
    matrix_version_id: uuid.UUID


async def create_world(factory: Factory, *, name: str = "Tenant") -> RiskWorld:
    """Tenant med admin, ét projekt, kataloger og publiceret tenantmatrix (runtime-rolle)."""
    tenant = await create_tenant(factory, name=name)
    async with tenant_transaction(factory, tenant.scope) as tx:
        unit_id = await add_unit(tx, tenant.admin_user_id)
        objective_id, category_id = await add_catalogs(tx, tenant.admin_user_id)
        config_id, version_id = await add_matrix_version(tx, tenant.admin_user_id)
    return RiskWorld(tenant, unit_id, objective_id, category_id, config_id, version_id)
