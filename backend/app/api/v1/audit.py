"""Auditlog (04 tag Audit; UX-024, UX-013 Auditspor): `listAuditEvents`. Kun læsning."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Path, Query

from app.api.auth import IdentityDep
from app.api.dependencies import AuditLogServiceDep
from app.api.v1.common import DEFAULT_PAGE_LIMIT, CursorQuery, LimitQuery, TenantHeader
from app.api.v1.risks import user_out
from app.api.v1.schemas import AuditEventListOut, AuditEventOut, PageMetaOut
from app.application.audit_log import AuditQuery
from app.domain.dashboard import mask_sensitive
from app.infrastructure.db.repositories.audit import AuditEventRecord, AuditFilter

router = APIRouter(tags=["Audit"])


def to_audit_out(event: AuditEventRecord) -> AuditEventOut:
    """F8-08/F8-09: ingen `source_ip`/`user_agent`; følsomme nøgler maskeres."""
    correlation = (
        str(event.correlation_id) if event.correlation_id is not None else event.request_id or ""
    )
    return AuditEventOut(
        id=str(event.id),
        actor=user_out(event.actor) if event.actor else None,
        action=event.action_type,
        object_type=event.object_type,
        object_id=event.object_id,
        before=mask_sensitive(event.before) if event.before is not None else None,
        after=mask_sensitive(event.after) if event.after is not None else None,
        occurred_at=event.occurred_at,
        correlation_id=correlation,
        unit_id=event.unit_id,
    )


@router.get(
    "/tenants/{tenantId}/audit-events",
    operation_id="listAuditEvents",
    response_model=AuditEventListOut,
)
async def list_audit_events(
    tenant_id: Annotated[uuid.UUID, Path(alias="tenantId")],
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: AuditLogServiceDep,
    limit: LimitQuery = DEFAULT_PAGE_LIMIT,
    cursor: CursorQuery = None,
    object_type: Annotated[str | None, Query(alias="objectType", max_length=100)] = None,
    object_id: Annotated[uuid.UUID | None, Query(alias="objectId")] = None,
    occurred_from: Annotated[datetime | None, Query(alias="from")] = None,
    occurred_to: Annotated[datetime | None, Query(alias="to")] = None,
) -> AuditEventListOut:
    page = await service.list(
        identity,
        x_tenant_id,
        tenant_id,
        AuditQuery(
            filters=AuditFilter(
                object_type=object_type,
                object_id=object_id,
                occurred_from=occurred_from,
                occurred_to=occurred_to,
            ),
            limit=limit,
            cursor=cursor,
        ),
    )
    return AuditEventListOut(
        items=[to_audit_out(e) for e in page.items],
        meta=PageMetaOut(limit=page.limit, next_cursor=page.next_cursor, has_more=page.has_more),
    )
