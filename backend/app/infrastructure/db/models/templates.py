"""Produktstyrede standardskabeloner (ikke tenantdata). 02: »Product-managed standard templates«."""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Integer, SmallInteger, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db.base import Base
from app.infrastructure.db.enums import (
    MatrixDimension,
    RiskZone,
    TemplateCatalogType,
    TemplateStatus,
    pg_enum,
)
from app.infrastructure.db.models._common import (
    UUID_TYPE,
    created_at,
    nn_text,
    opt_text,
    opt_timestamp,
    ref,
    uuid_pk,
)


def _template_version_fk(primary_key: bool) -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID_TYPE,
        ForeignKey(ref("product_template_versions", "id"), ondelete="CASCADE"),
        primary_key=primary_key,
        nullable=False,
    )


class ProductTemplateVersion(Base):
    __tablename__ = "product_template_versions"
    __table_args__ = (UniqueConstraint("version_no", name="uq_product_template_version"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = nn_text()
    status: Mapped[TemplateStatus] = mapped_column(
        pg_enum("template_status"), nullable=False, server_default=text("'draft'")
    )
    release_notes: Mapped[str | None] = opt_text()
    published_at: Mapped[datetime | None] = opt_timestamp()
    created_at: Mapped[datetime] = created_at()


class ProductTemplateLevelLabel(Base):
    __tablename__ = "product_template_level_labels"

    template_version_id: Mapped[uuid.UUID] = _template_version_fk(primary_key=True)
    dimension: Mapped[MatrixDimension] = mapped_column(
        pg_enum("matrix_dimension"), primary_key=True
    )
    level: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    label_da: Mapped[str] = nn_text()
    label_en: Mapped[str] = nn_text()
    description_da: Mapped[str | None] = opt_text()
    description_en: Mapped[str | None] = opt_text()


class ProductTemplateMatrixCell(Base):
    __tablename__ = "product_template_matrix_cells"

    template_version_id: Mapped[uuid.UUID] = _template_version_fk(primary_key=True)
    probability: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    impact: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    zone: Mapped[RiskZone] = mapped_column(pg_enum("risk_zone"), nullable=False)


class ProductTemplateCatalogItem(Base):
    __tablename__ = "product_template_catalog_items"
    __table_args__ = (
        UniqueConstraint(
            "template_version_id", "catalog_type", "code", name="uq_template_catalog_code"
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    template_version_id: Mapped[uuid.UUID] = _template_version_fk(primary_key=False)
    catalog_type: Mapped[TemplateCatalogType] = mapped_column(
        pg_enum("template_catalog_type"), nullable=False
    )
    code: Mapped[str] = nn_text()
    name_da: Mapped[str] = nn_text()
    name_en: Mapped[str] = nn_text()
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
