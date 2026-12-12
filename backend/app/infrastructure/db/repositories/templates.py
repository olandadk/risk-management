"""Produktskabelonen (02 `product_template_*`): kun læseadgang for runtime-rollen (02b).

Bruges til lazy instantiering af tenantens standardkonfiguration (F5-01; ONB-001, ONB-008).
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import select

from app.infrastructure.db.enums import (
    MatrixDimension,
    RiskZone,
    TemplateCatalogType,
    TemplateStatus,
)
from app.infrastructure.db.models import (
    ProductTemplateCatalogItem,
    ProductTemplateLevelLabel,
    ProductTemplateMatrixCell,
    ProductTemplateVersion,
    Tenant,
)
from app.infrastructure.db.tenant_session import TenantSession


@dataclass(frozen=True, slots=True)
class TemplateLevel:
    dimension: MatrixDimension
    level: int
    label_da: str
    label_en: str
    description_da: str | None
    description_en: str | None


@dataclass(frozen=True, slots=True)
class TemplateItem:
    catalog_type: TemplateCatalogType
    code: str
    name_da: str
    name_en: str


@dataclass(frozen=True, slots=True)
class Template:
    id: uuid.UUID
    version_no: int
    levels: tuple[TemplateLevel, ...]
    cells: tuple[tuple[int, int, RiskZone], ...]
    items: tuple[TemplateItem, ...]


class TemplateRepository:
    def __init__(self, tx: TenantSession) -> None:
        self._tx = tx

    async def _version_id(self) -> uuid.UUID | None:
        """Tenantens skabelonversion (`tenants.template_version_id`), ellers seneste publicerede."""
        session = self._tx.session
        pinned = await session.scalar(
            select(Tenant.template_version_id).where(Tenant.id == self._tx.scope.tenant_id)
        )
        if pinned is not None:
            return uuid.UUID(str(pinned))
        latest = await session.scalar(
            select(ProductTemplateVersion.id)
            .where(ProductTemplateVersion.status == TemplateStatus.PUBLISHED)
            .order_by(ProductTemplateVersion.version_no.desc())
            .limit(1)
        )
        return None if latest is None else uuid.UUID(str(latest))

    async def load(self) -> Template | None:
        version_id = await self._version_id()
        if version_id is None:
            return None
        session = self._tx.session
        version = await session.get(ProductTemplateVersion, version_id)
        if version is None:  # pragma: no cover – FK sikrer eksistens
            return None
        labels = (
            await session.scalars(
                select(ProductTemplateLevelLabel).where(
                    ProductTemplateLevelLabel.template_version_id == version_id
                )
            )
        ).all()
        cells = (
            await session.scalars(
                select(ProductTemplateMatrixCell).where(
                    ProductTemplateMatrixCell.template_version_id == version_id
                )
            )
        ).all()
        items = (
            await session.scalars(
                select(ProductTemplateCatalogItem)
                .where(ProductTemplateCatalogItem.template_version_id == version_id)
                .order_by(ProductTemplateCatalogItem.sort_order, ProductTemplateCatalogItem.code)
            )
        ).all()
        return Template(
            id=version.id,
            version_no=version.version_no,
            levels=tuple(
                TemplateLevel(
                    MatrixDimension(label.dimension),
                    label.level,
                    label.label_da,
                    label.label_en,
                    label.description_da,
                    label.description_en,
                )
                for label in labels
            ),
            cells=tuple((c.probability, c.impact, RiskZone(c.zone)) for c in cells),
            items=tuple(
                TemplateItem(TemplateCatalogType(i.catalog_type), i.code, i.name_da, i.name_en)
                for i in items
            ),
        )
