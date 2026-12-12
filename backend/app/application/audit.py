"""Fælles audit-hjælpere. Auditposter skrives server-side i samme transaktion (06 §7.3).

`audit_events.action_type` er fri tekst i 02; konventionen er `<objekt>.<handling>` og samles her.
"""

import uuid

from app.core.correlation import get_correlation_id

ACTION_TENANT_UPDATED = "tenant.updated"
OBJECT_TENANT = "tenant"


def correlation_reference() -> tuple[uuid.UUID | None, str | None]:
    """(`correlation_id` hvis UUID, `request_id` = rå korrelations-ID) til audit_events."""
    raw = get_correlation_id()
    if not raw:
        return None, None
    try:
        return uuid.UUID(raw), raw
    except ValueError:
        return None, raw
