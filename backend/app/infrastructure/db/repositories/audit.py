"""Append-only auditlog (02 audit_events). Skrives i samme transaktion som forretningsændringen."""

import uuid
from typing import Any

from sqlalchemy import insert

from app.infrastructure.db.models import AuditEvent
from app.infrastructure.db.tenant_session import TenantSession


async def append_audit_event(
    tx: TenantSession,
    *,
    actor_user_id: uuid.UUID,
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
