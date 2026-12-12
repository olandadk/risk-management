"""Lazy instantiering af tenantens standardkonfiguration fra produktskabelonen (F5-01).

ONB-001/ONB-008: en ny tenant skal have en brugbar standardmatrix og fælles kataloger fra den
versionsstyrede skabelon. Første Fase 5-operation i tenanten opretter dem i samme transaktion.
Markøren er eksistensen af en tenantniveau-`matrix_configurations`-række; samtidige kald
serialiseres med en advisory lock, så instantieringen sker præcis én gang.
"""

import uuid

from sqlalchemy import select

from app.application.audit import (
    ACTION_TENANT_TEMPLATE_INSTANTIATED,
    OBJECT_TENANT,
    correlation_reference,
)
from app.domain.policy import Principal
from app.infrastructure.db.enums import PreferredLanguage, TemplateCatalogType
from app.infrastructure.db.models import RiskCategory, RiskObjective, User
from app.infrastructure.db.repositories.audit import append_audit_event
from app.infrastructure.db.repositories.catalogs import CatalogRepository, NewCatalogItem
from app.infrastructure.db.repositories.matrix import LevelRow, MatrixRepository
from app.infrastructure.db.repositories.templates import TemplateRepository
from app.infrastructure.db.tenant_session import TenantSession

TENANT_CONFIGURATION_NAME = "Standard"


async def _language(tx: TenantSession, user_id: uuid.UUID) -> PreferredLanguage:
    """F5-02: opretterens profilsprog."""
    value = await tx.session.scalar(
        select(User.preferred_language).where(
            User.tenant_id == tx.scope.tenant_id, User.id == user_id
        )
    )
    return PreferredLanguage(value) if value is not None else PreferredLanguage.DA


async def ensure_tenant_defaults(tx: TenantSession, principal: Principal) -> None:
    matrix = MatrixRepository(tx)
    if await matrix.tenant_configuration_exists():
        return
    await matrix.lock("defaults")
    if await matrix.tenant_configuration_exists():
        return
    template = await TemplateRepository(tx).load()
    if template is None:
        return  # Ingen publiceret skabelon: intet at instantiere (getTenantMatrix → 404).

    actor = principal.user_id
    configuration_id = await matrix.create_configuration(None, TENANT_CONFIGURATION_NAME, actor)
    version_id = await matrix.publish(
        configuration_id,
        [
            LevelRow(
                level.dimension,
                level.level,
                level.label_da,
                level.label_en,
                level.description_da,
                level.description_en,
            )
            for level in template.levels
        ],
        list(template.cells),
        actor,
    )

    english = await _language(tx, actor) == PreferredLanguage.EN
    created = {TemplateCatalogType.RISK_CATEGORY: 0, TemplateCatalogType.RISK_OBJECTIVE: 0}
    for catalog_type, model in (
        (TemplateCatalogType.RISK_CATEGORY, RiskCategory),
        (TemplateCatalogType.RISK_OBJECTIVE, RiskObjective),
    ):
        repo = CatalogRepository(tx, model)
        existing_codes = await repo.tenant_codes()
        for item in template.items:
            if item.catalog_type != catalog_type or item.code in existing_codes:
                continue
            name = item.name_en if english else item.name_da
            if await repo.name_taken(None, name):
                continue
            code = item.code if catalog_type == TemplateCatalogType.RISK_CATEGORY else None
            await repo.create(
                NewCatalogItem(name=name, description=None, unit_id=None, code=code), actor
            )
            created[catalog_type] += 1

    correlation_id, request_id = correlation_reference()
    await append_audit_event(
        tx,
        actor_user_id=actor,
        action_type=ACTION_TENANT_TEMPLATE_INSTANTIATED,
        object_type=OBJECT_TENANT,
        object_id=tx.scope.tenant_id,
        before=None,
        after={
            "templateVersionNo": template.version_no,
            "matrixVersionId": str(version_id),
            "riskCategories": created[TemplateCatalogType.RISK_CATEGORY],
            "riskObjectives": created[TemplateCatalogType.RISK_OBJECTIVE],
        },
        correlation_id=correlation_id,
        request_id=request_id,
        unit_id=None,
    )
