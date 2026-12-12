"""Mitigerende handlinger, handlingshistorik og Target-referencer (02: »Mitigating actions …«)."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Date,
    Index,
    Integer,
    PrimaryKeyConstraint,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db.base import Base
from app.infrastructure.db.enums import ActionScope, ActionStatus, pg_enum
from app.infrastructure.db.models._common import (
    created_at,
    nn_text,
    nn_uuid,
    opt_timestamp,
    opt_uuid,
    row_version,
    tenant_fk,
    tenant_id_plain,
    updated_at,
    uuid_pk,
)


class MitigatingAction(Base):
    __tablename__ = "mitigating_actions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_action_tenant_id"),
        tenant_fk("risk_id", "risks"),
        tenant_fk("unit_id", "organizational_units"),
        tenant_fk("responsible_user_id", "users"),
        tenant_fk("created_by", "users"),
        tenant_fk("updated_by", "users"),
        Index(
            "ix_actions_dashboard",
            "tenant_id",
            "status",
            "deadline",
            "risk_id",
            postgresql_where=text(
                "status = ANY (ARRAY['not_started'::risk_management.action_status, "
                "'in_progress'::risk_management.action_status])"
            ),
        ),
        Index("ix_actions_risk", "tenant_id", "risk_id", "scope", "unit_id"),
    )

    row_version: Mapped[int] = row_version()
    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_id_plain()
    risk_id: Mapped[uuid.UUID] = nn_uuid()
    scope: Mapped[ActionScope] = mapped_column(pg_enum("action_scope"), nullable=False)
    unit_id: Mapped[uuid.UUID | None] = opt_uuid()
    description: Mapped[str] = nn_text()
    responsible_user_id: Mapped[uuid.UUID] = nn_uuid()
    deadline: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[ActionStatus] = mapped_column(
        pg_enum("action_status"), nullable=False, server_default=text("'not_started'")
    )
    expected_effect: Mapped[str] = nn_text()
    completed_at: Mapped[datetime | None] = opt_timestamp()
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID] = nn_uuid()
    updated_at: Mapped[datetime] = updated_at()
    updated_by: Mapped[uuid.UUID] = nn_uuid()


class ActionUnitLink(Base):
    __tablename__ = "action_unit_links"
    __table_args__ = (
        PrimaryKeyConstraint("tenant_id", "action_id", "unit_id"),
        tenant_fk("action_id", "mitigating_actions", ondelete="CASCADE"),
        tenant_fk("unit_id", "organizational_units"),
        tenant_fk("linked_by", "users"),
    )

    row_version: Mapped[int] = row_version()
    tenant_id: Mapped[uuid.UUID] = tenant_id_plain()
    action_id: Mapped[uuid.UUID] = nn_uuid()
    unit_id: Mapped[uuid.UUID] = nn_uuid()
    linked_at: Mapped[datetime] = created_at()
    linked_by: Mapped[uuid.UUID] = nn_uuid()


class MitigatingActionHistory(Base):
    __tablename__ = "mitigating_action_history"
    __table_args__ = (
        UniqueConstraint("tenant_id", "action_id", "version_no", name="uq_action_history_version"),
        tenant_fk("action_id", "mitigating_actions"),
        tenant_fk("responsible_user_id", "users"),
        tenant_fk("changed_by", "users"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tenant_id: Mapped[uuid.UUID] = tenant_id_plain()
    action_id: Mapped[uuid.UUID] = nn_uuid()
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[str] = nn_text()
    responsible_user_id: Mapped[uuid.UUID] = nn_uuid()
    deadline: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[ActionStatus] = mapped_column(pg_enum("action_status"), nullable=False)
    expected_effect: Mapped[str] = nn_text()
    changed_at: Mapped[datetime] = created_at()
    changed_by: Mapped[uuid.UUID] = nn_uuid()


class AssessmentTargetAction(Base):
    __tablename__ = "assessment_target_actions"
    __table_args__ = (
        PrimaryKeyConstraint("tenant_id", "assessment_id", "action_id"),
        tenant_fk("assessment_id", "risk_assessments", ondelete="RESTRICT"),
        tenant_fk("action_id", "mitigating_actions", ondelete="RESTRICT"),
        tenant_fk("linked_by", "users"),
    )

    row_version: Mapped[int] = row_version()
    tenant_id: Mapped[uuid.UUID] = tenant_id_plain()
    assessment_id: Mapped[uuid.UUID] = nn_uuid()
    action_id: Mapped[uuid.UUID] = nn_uuid()
    linked_at: Mapped[datetime] = created_at()
    linked_by: Mapped[uuid.UUID] = nn_uuid()
