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


# Fase 4 (IAM-010): rolle- og medlemskabsændringer samt enheder. Snapshots indeholder ingen
# personoplysninger (navn/e-mail), så auditsporet ikke hindrer senere anonymisering (IAM-014).
ACTION_TENANT_MEMBER_CREATED = "tenant_member.created"
ACTION_TENANT_MEMBER_UPDATED = "tenant_member.updated"
OBJECT_TENANT_MEMBER = "tenant_member"
ACTION_UNIT_CREATED = "unit.created"
ACTION_UNIT_UPDATED = "unit.updated"
OBJECT_UNIT = "organizational_unit"
ACTION_UNIT_MEMBERSHIP_CREATED = "unit_membership.created"
ACTION_UNIT_MEMBERSHIP_UPDATED = "unit_membership.updated"
OBJECT_UNIT_MEMBERSHIP = "unit_membership"
