"""Audit, anonymisering, retention og idempotens (02: »… retention and audit«, »Idempotency«).

`audit_events` og `user_anonymization_events` er append-only. `retention_policies` er
inaktive i MVP. `idempotency_keys` persisterer svar for synkrone POST-mutationer.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Index,
    Integer,
    PrimaryKeyConstraint,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db.base import Base
from app.infrastructure.db.models._common import (
    TIMESTAMPTZ,
    created_at,
    is_active,
    nn_text,
    nn_uuid,
    opt_text,
    opt_uuid,
    row_version,
    tenant_fk,
    tenant_id_plain,
    tenant_id_to_tenants,
    updated_at,
    uuid_pk,
)


class RetentionPolicy(Base):
    __tablename__ = "retention_policies"
    __table_args__ = (
        UniqueConstraint("tenant_id", "entity_type", name="uq_retention_policy"),
        tenant_fk("created_by", "users"),
        tenant_fk("updated_by", "users"),
        {
            "comment": "Future-ready retention configuration. MVP creates policies disabled; "
            "later releases may enable them without a schema redesign."
        },
    )

    row_version: Mapped[int] = row_version()
    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_id_to_tenants("CASCADE")
    policy_name: Mapped[str] = nn_text()
    entity_type: Mapped[str] = nn_text()
    retention_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_enabled: Mapped[bool] = is_active(default=False)
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID] = nn_uuid()
    updated_at: Mapped[datetime] = updated_at()
    updated_by: Mapped[uuid.UUID] = nn_uuid()


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        tenant_fk("actor_user_id", "users"),
        tenant_fk("unit_id", "organizational_units"),
        {
            "comment": "Append-only technical audit trail. Backend writes audit rows "
            "in the same transaction as business changes."
        },
    )

    unit_id: Mapped[uuid.UUID | None] = opt_uuid()
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tenant_id: Mapped[uuid.UUID] = tenant_id_to_tenants("RESTRICT")
    actor_user_id: Mapped[uuid.UUID | None] = opt_uuid()
    action_type: Mapped[str] = nn_text()
    object_type: Mapped[str] = nn_text()
    object_id: Mapped[uuid.UUID | None] = opt_uuid()
    occurred_at: Mapped[datetime] = created_at()
    before_data: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    after_data: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    correlation_id: Mapped[uuid.UUID | None] = opt_uuid()
    request_id: Mapped[str | None] = opt_text()
    source_ip: Mapped[str | None] = mapped_column(INET, nullable=True)
    user_agent: Mapped[str | None] = opt_text()


Index(
    "ix_audit_events_object",
    AuditEvent.tenant_id,
    AuditEvent.object_type,
    AuditEvent.object_id,
    AuditEvent.occurred_at.desc(),
)
Index(
    "ix_audit_events_actor",
    AuditEvent.tenant_id,
    AuditEvent.actor_user_id,
    AuditEvent.occurred_at.desc(),
    postgresql_where=text("actor_user_id IS NOT NULL"),
)
Index(
    "ix_audit_events_correlation",
    AuditEvent.tenant_id,
    AuditEvent.correlation_id,
    postgresql_where=text("correlation_id IS NOT NULL"),
)


class UserAnonymizationEvent(Base):
    __tablename__ = "user_anonymization_events"
    __table_args__ = (
        tenant_fk("user_id", "users"),
        tenant_fk("performed_by", "users"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tenant_id: Mapped[uuid.UUID] = tenant_id_plain()
    user_id: Mapped[uuid.UUID] = nn_uuid()
    event_type: Mapped[str] = nn_text()
    reason: Mapped[str] = nn_text()
    occurred_at: Mapped[datetime] = created_at()
    performed_by: Mapped[uuid.UUID] = nn_uuid()


Index(
    "ix_user_anonymization_events",
    UserAnonymizationEvent.tenant_id,
    UserAnonymizationEvent.user_id,
    UserAnonymizationEvent.occurred_at.desc(),
)


class IdempotencyKey(Base):
    __tablename__ = "idempotency_keys"
    __table_args__ = (
        PrimaryKeyConstraint("tenant_id", "idempotency_key"),
        Index("ix_idempotency_keys_expires", "expires_at"),
    )

    tenant_id: Mapped[uuid.UUID] = tenant_id_to_tenants("CASCADE")
    idempotency_key: Mapped[str] = nn_text()
    operation_id: Mapped[str] = nn_text()
    request_sha256: Mapped[str] = nn_text()
    response_status: Mapped[int] = mapped_column(Integer, nullable=False)
    response_body: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = created_at()
    expires_at: Mapped[datetime] = mapped_column(
        TIMESTAMPTZ, nullable=False, server_default=text("(now() + '24:00:00'::interval)")
    )
