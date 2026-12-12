"""Risk Objectives og risikokategorier (02: »Risk Objectives and categories«)."""

import uuid
from datetime import datetime

from sqlalchemy import Computed, Index, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db.base import Base
from app.infrastructure.db.models._common import (
    created_at,
    is_active,
    nn_text,
    nn_uuid,
    opt_text,
    opt_uuid,
    row_version,
    tenant_fk,
    tenant_id_to_tenants,
    updated_at,
    uuid_pk,
)

_NORMALIZED_NAME = "lower(btrim(name))"


class RiskObjective(Base):
    __tablename__ = "risk_objectives"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_objective_tenant_id"),
        tenant_fk("unit_id", "organizational_units"),
        tenant_fk("created_by", "users"),
        tenant_fk("updated_by", "users"),
        Index(
            "uq_objective_tenant_name",
            "tenant_id",
            "normalized_name",
            unique=True,
            postgresql_where=text("unit_id IS NULL"),
        ),
        Index(
            "uq_objective_unit_name",
            "tenant_id",
            "unit_id",
            "normalized_name",
            unique=True,
            postgresql_where=text("unit_id IS NOT NULL"),
        ),
        Index("ix_objectives_available", "tenant_id", "unit_id", "is_active"),
    )

    row_version: Mapped[int] = row_version()
    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_id_to_tenants("RESTRICT")
    unit_id: Mapped[uuid.UUID | None] = opt_uuid()
    name: Mapped[str] = nn_text()
    normalized_name: Mapped[str] = mapped_column(Text, Computed(_NORMALIZED_NAME, persisted=True))
    description: Mapped[str | None] = opt_text()
    is_active: Mapped[bool] = is_active()
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID] = nn_uuid()
    updated_at: Mapped[datetime] = updated_at()
    updated_by: Mapped[uuid.UUID] = nn_uuid()


class RiskCategory(Base):
    __tablename__ = "risk_categories"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_category_tenant_id"),
        tenant_fk("unit_id", "organizational_units"),
        tenant_fk("parent_category_id", "risk_categories"),
        tenant_fk("created_by", "users"),
        tenant_fk("updated_by", "users"),
        Index(
            "uq_category_tenant_name",
            "tenant_id",
            "normalized_name",
            unique=True,
            postgresql_where=text("unit_id IS NULL"),
        ),
        Index(
            "uq_category_unit_name",
            "tenant_id",
            "unit_id",
            "normalized_name",
            unique=True,
            postgresql_where=text("unit_id IS NOT NULL"),
        ),
        Index(
            "uq_category_tenant_code",
            "tenant_id",
            "code",
            unique=True,
            postgresql_where=text("unit_id IS NULL AND code IS NOT NULL"),
        ),
        Index("ix_categories_available", "tenant_id", "unit_id", "is_active"),
    )

    row_version: Mapped[int] = row_version()
    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_id_to_tenants("RESTRICT")
    unit_id: Mapped[uuid.UUID | None] = opt_uuid()
    parent_category_id: Mapped[uuid.UUID | None] = opt_uuid()
    code: Mapped[str | None] = opt_text()
    name: Mapped[str] = nn_text()
    normalized_name: Mapped[str] = mapped_column(Text, Computed(_NORMALIZED_NAME, persisted=True))
    description: Mapped[str | None] = opt_text()
    is_active: Mapped[bool] = is_active()
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID] = nn_uuid()
    updated_at: Mapped[datetime] = updated_at()
    updated_by: Mapped[uuid.UUID] = nn_uuid()
