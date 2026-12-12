"""Risici, Risk ID-tællere, status-/ejerskabshistorik og enhedslinks (02: »Risks, IDs …«).

`business_id` (Risk ID) tildeles af triggeren `assign_risk_business_id()` concurrency-sikkert
via `unit_risk_counters`; ORM'en sender den ikke og henter den via RETURNING.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Date,
    FetchedValue,
    Index,
    PrimaryKeyConstraint,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db.base import Base
from app.infrastructure.db.enums import RiskStatus, pg_enum
from app.infrastructure.db.models._common import (
    TIMESTAMPTZ,
    UUID_TYPE,
    created_at,
    nn_text,
    nn_uuid,
    opt_text,
    opt_timestamp,
    opt_uuid,
    row_version,
    tenant_fk,
    tenant_id_plain,
    tenant_id_to_tenants,
    updated_at,
    uuid_pk,
)

_ACTIVE_NOT_DELETED = (
    "deleted_at IS NULL AND status = ANY (ARRAY["
    "'open'::risk_management.risk_status, "
    "'mitigating'::risk_management.risk_status, "
    "'accepted'::risk_management.risk_status])"
)


class UnitRiskCounter(Base):
    __tablename__ = "unit_risk_counters"
    __table_args__ = (
        PrimaryKeyConstraint("tenant_id", "unit_id"),
        tenant_fk("unit_id", "organizational_units", ondelete="CASCADE"),
    )

    row_version: Mapped[int] = row_version()
    tenant_id: Mapped[uuid.UUID] = tenant_id_plain()
    unit_id: Mapped[uuid.UUID] = nn_uuid()
    next_number: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("1"))


class Risk(Base):
    __tablename__ = "risks"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_risk_tenant_id"),
        UniqueConstraint("tenant_id", "business_id", name="uq_risk_business_id"),
        tenant_fk("origin_unit_id", "organizational_units"),
        tenant_fk("owner_unit_id", "organizational_units"),
        tenant_fk("risk_objective_id", "risk_objectives"),
        tenant_fk("risk_category_id", "risk_categories"),
        tenant_fk("owner_user_id", "users"),
        tenant_fk("closed_by", "users"),
        tenant_fk("deleted_by", "users"),
        tenant_fk("created_by", "users"),
        tenant_fk("updated_by", "users"),
        Index(
            "ix_risks_register",
            "tenant_id",
            "owner_unit_id",
            "status",
            "business_id",
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "ix_risks_matrix_active",
            "tenant_id",
            "owner_unit_id",
            "id",
            postgresql_where=text(_ACTIVE_NOT_DELETED),
        ),
        Index(
            "ix_risks_review_date",
            "tenant_id",
            "owner_unit_id",
            "next_review_date",
            postgresql_where=text(_ACTIVE_NOT_DELETED),
        ),
        Index(
            "ix_risks_owner_user",
            "tenant_id",
            "owner_user_id",
            postgresql_where=text("owner_user_id IS NOT NULL AND deleted_at IS NULL"),
        ),
    )

    row_version: Mapped[int] = row_version()
    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_id_to_tenants("RESTRICT")
    business_id: Mapped[str] = mapped_column(Text, nullable=False, server_default=FetchedValue())
    origin_unit_id: Mapped[uuid.UUID] = nn_uuid()
    owner_unit_id: Mapped[uuid.UUID] = nn_uuid()
    risk_objective_id: Mapped[uuid.UUID | None] = opt_uuid()
    risk_category_id: Mapped[uuid.UUID | None] = opt_uuid()
    owner_user_id: Mapped[uuid.UUID | None] = opt_uuid()
    title: Mapped[str] = nn_text()
    risk_event: Mapped[str | None] = opt_text()
    cause: Mapped[str | None] = opt_text()
    consequence: Mapped[str | None] = opt_text()
    status: Mapped[RiskStatus] = mapped_column(
        pg_enum("risk_status"), nullable=False, server_default=text("'draft'")
    )
    next_review_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # Sættes/ryddes af validate_risk_write() ved lukning/genåbning → hentes via RETURNING.
    closed_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMPTZ, nullable=True, server_onupdate=FetchedValue()
    )
    closed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID_TYPE, nullable=True, server_onupdate=FetchedValue()
    )
    closure_reason: Mapped[str | None] = mapped_column(
        Text, nullable=True, server_onupdate=FetchedValue()
    )
    deleted_at: Mapped[datetime | None] = opt_timestamp()
    deleted_by: Mapped[uuid.UUID | None] = opt_uuid()
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID] = nn_uuid()
    updated_at: Mapped[datetime] = updated_at()
    updated_by: Mapped[uuid.UUID] = nn_uuid()


Index("ix_risks_search_title", Risk.tenant_id, func.lower(Risk.title))


class RiskStatusHistory(Base):
    __tablename__ = "risk_status_history"
    __table_args__ = (
        tenant_fk("risk_id", "risks"),
        tenant_fk("changed_by", "users"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tenant_id: Mapped[uuid.UUID] = tenant_id_plain()
    risk_id: Mapped[uuid.UUID] = nn_uuid()
    from_status: Mapped[RiskStatus | None] = mapped_column(pg_enum("risk_status"), nullable=True)
    to_status: Mapped[RiskStatus] = mapped_column(pg_enum("risk_status"), nullable=False)
    reason: Mapped[str | None] = opt_text()
    changed_at: Mapped[datetime] = created_at()
    changed_by: Mapped[uuid.UUID] = nn_uuid()


Index(
    "ix_risk_status_history",
    RiskStatusHistory.tenant_id,
    RiskStatusHistory.risk_id,
    RiskStatusHistory.changed_at.desc(),
)


class RiskOwnershipHistory(Base):
    __tablename__ = "risk_ownership_history"
    __table_args__ = (
        tenant_fk("risk_id", "risks"),
        tenant_fk("from_owner_unit_id", "organizational_units"),
        tenant_fk("to_owner_unit_id", "organizational_units"),
        tenant_fk("changed_by", "users"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tenant_id: Mapped[uuid.UUID] = tenant_id_plain()
    risk_id: Mapped[uuid.UUID] = nn_uuid()
    from_owner_unit_id: Mapped[uuid.UUID | None] = opt_uuid()
    to_owner_unit_id: Mapped[uuid.UUID] = nn_uuid()
    changed_at: Mapped[datetime] = created_at()
    changed_by: Mapped[uuid.UUID] = nn_uuid()


class RiskUnitLink(Base):
    __tablename__ = "risk_unit_links"
    __table_args__ = (
        PrimaryKeyConstraint("tenant_id", "risk_id", "unit_id"),
        UniqueConstraint("tenant_id", "id", name="uq_risk_link_id"),
        tenant_fk("risk_id", "risks", ondelete="CASCADE"),
        tenant_fk("unit_id", "organizational_units"),
        tenant_fk("linked_by", "users"),
        Index("ix_risk_unit_links_unit", "tenant_id", "unit_id", "risk_id"),
    )

    # Ikke primærnøgle i SQL: `id uuid NOT NULL DEFAULT gen_random_uuid()` + uq_risk_link_id.
    id: Mapped[uuid.UUID] = mapped_column(
        UUID_TYPE, nullable=False, server_default=text("gen_random_uuid()")
    )
    row_version: Mapped[int] = row_version()
    tenant_id: Mapped[uuid.UUID] = tenant_id_plain()
    risk_id: Mapped[uuid.UUID] = nn_uuid()
    unit_id: Mapped[uuid.UUID] = nn_uuid()
    linked_at: Mapped[datetime] = created_at()
    linked_by: Mapped[uuid.UUID] = nn_uuid()
