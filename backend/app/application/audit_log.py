"""Auditvisning (UX-024, UX-013 Auditspor; 04 `listAuditEvents`; F8-08–F8-10).

Kun virksomhedsadministrator (403 ellers); `tenantId` i path skal være den valgte tenant (404).
Auditposter er read-only; der findes ingen redigerings- eller sletteoperation.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from app.application.pagination import Page, decode_cursor, make_page
from app.application.tenant_context import TenantContextFactory
from app.domain.dashboard import require_audit_range
from app.domain.errors import NotFoundError, RequestValidationFailedError
from app.domain.identity import EntraIdentity
from app.domain.policy import Permission, require
from app.infrastructure.db.repositories.audit import (
    AuditEventRecord,
    AuditFilter,
    list_audit_events,
)


@dataclass(frozen=True, slots=True)
class AuditQuery:
    filters: AuditFilter
    limit: int
    cursor: str | None


def _decode(cursor: str | None) -> tuple[datetime, int] | None:
    values = decode_cursor(cursor, 2)
    if values is None:
        return None
    try:
        return datetime.fromisoformat(values[0]), int(values[1])
    except ValueError:
        raise RequestValidationFailedError("query.cursor", "Invalid cursor") from None


class AuditLogService:
    def __init__(self, contexts: TenantContextFactory) -> None:
        self._contexts = contexts

    async def list(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        tenant_id: uuid.UUID,
        query: AuditQuery,
    ) -> Page[AuditEventRecord]:
        require_audit_range(query.filters.occurred_from, query.filters.occurred_to)
        after = _decode(query.cursor)
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            if tenant_id != principal.scope.tenant_id:
                raise NotFoundError()
            require(principal, Permission.AUDIT_READ)
            rows = await list_audit_events(tx, query.filters, limit=query.limit, after=after)
        return make_page(rows, query.limit, lambda r: (r.occurred_at.isoformat(), r.id))
