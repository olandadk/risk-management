"""Append-only auditlog (02 audit_events). Skrives i samme transaktion som forretningsændringen."""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import insert, literal, select, tuple_

from app.infrastructure.db.enums import UserStatus
from app.infrastructure.db.models import AuditEvent, User
from app.infrastructure.db.repositories.risks import UserRecord
from app.infrastructure.db.tenant_session import TenantSession


async def append_audit_event(
    tx: TenantSession,
    *,
    actor_user_id: uuid.UUID | None,
    action_type: str,
    object_type: str,
    object_id: uuid.UUID | None,
    before: dict[str, Any] | None,
    after: dict[str, Any] | None,
    correlation_id: uuid.UUID | None,
    request_id: str | None,
    unit_id: uuid.UUID | None = None,
) -> None:
    await tx.session.execute(
        insert(AuditEvent).values(
            tenant_id=tx.scope.tenant_id,
            unit_id=unit_id,
            actor_user_id=actor_user_id,
            action_type=action_type,
            object_type=object_type,
            object_id=object_id,
            before_data=before,
            after_data=after,
            correlation_id=correlation_id,
            request_id=request_id,
        )
    )


# ---------------------------------------------------------------------------- læsning (Fase 8)


@dataclass(frozen=True, slots=True)
class AuditFilter:
    """F8-08: `objectType` præcist, `objectId`, `from` inklusiv og `to` eksklusiv."""

    object_type: str | None = None
    object_id: uuid.UUID | None = None
    occurred_from: datetime | None = None
    occurred_to: datetime | None = None


@dataclass(frozen=True, slots=True)
class AuditEventRecord:
    id: int
    actor: UserRecord | None
    action_type: str
    object_type: str
    object_id: uuid.UUID
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    occurred_at: datetime
    correlation_id: uuid.UUID | None
    request_id: str | None
    unit_id: uuid.UUID | None


async def list_audit_events(
    tx: TenantSession,
    filters: AuditFilter,
    *,
    limit: int,
    after: tuple[datetime, int] | None,
) -> list[AuditEventRecord]:
    """UX-024: nyeste først (`occurred_at`, `id`) med keyset-cursor. `source_ip` og
    `user_agent` hentes aldrig (F8-09). Poster uden objekt-ID udelades (04 kræver `objectId`)."""
    e = AuditEvent
    stmt = (
        select(
            e.id,
            e.action_type,
            e.object_type,
            e.object_id,
            e.before_data,
            e.after_data,
            e.occurred_at,
            e.correlation_id,
            e.request_id,
            e.unit_id,
            User.id.label("user_id"),
            User.display_name,
            User.email,
            User.status.label("user_status"),
        )
        .outerjoin(User, (User.tenant_id == e.tenant_id) & (User.id == e.actor_user_id))
        .where(e.tenant_id == tx.scope.tenant_id, e.object_id.is_not(None))
    )
    if filters.object_type is not None:
        stmt = stmt.where(e.object_type == filters.object_type)
    if filters.object_id is not None:
        stmt = stmt.where(e.object_id == filters.object_id)
    if filters.occurred_from is not None:
        stmt = stmt.where(e.occurred_at >= filters.occurred_from)
    if filters.occurred_to is not None:
        stmt = stmt.where(e.occurred_at < filters.occurred_to)
    if after is not None:
        stmt = stmt.where(
            tuple_(e.occurred_at, e.id) < tuple_(literal(after[0]), literal(after[1]))
        )
    stmt = stmt.order_by(e.occurred_at.desc(), e.id.desc()).limit(limit + 1)
    rows = (await tx.session.execute(stmt)).all()
    return [
        AuditEventRecord(
            id=row.id,
            actor=(
                UserRecord(
                    id=row.user_id,
                    display_name=row.display_name,
                    email=row.email,
                    is_active=UserStatus(row.user_status) == UserStatus.ACTIVE,
                )
                if row.user_id is not None
                else None
            ),
            action_type=row.action_type,
            object_type=row.object_type,
            object_id=row.object_id,
            before=row.before_data,
            after=row.after_data,
            occurred_at=row.occurred_at,
            correlation_id=row.correlation_id,
            request_id=row.request_id,
            unit_id=row.unit_id,
        )
        for row in rows
    ]
