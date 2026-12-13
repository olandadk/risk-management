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

# Fase 5 (OBJ-008, MAT-020): kataloger og matrixversioner. CR-2026-12-12-fase5-catalogs-matrix.
ACTION_RISK_OBJECTIVE_CREATED = "risk_objective.created"
ACTION_RISK_OBJECTIVE_UPDATED = "risk_objective.updated"
OBJECT_RISK_OBJECTIVE = "risk_objective"
ACTION_RISK_CATEGORY_CREATED = "risk_category.created"
ACTION_RISK_CATEGORY_UPDATED = "risk_category.updated"
OBJECT_RISK_CATEGORY = "risk_category"
ACTION_MATRIX_VERSION_PUBLISHED = "matrix_version.published"
ACTION_UNIT_MATRIX_RETURNED = "matrix_configuration.deactivated"
OBJECT_MATRIX_VERSION = "matrix_version"
OBJECT_MATRIX_CONFIGURATION = "matrix_configuration"
ACTION_TENANT_TEMPLATE_INSTANTIATED = "tenant_template.instantiated"

# Fase 6 (RSK-011, RSK-033, DEL-006, 01 §12.3): risikolivscyklus og gemte vurderinger.
# CR-2026-12-12-fase6-risks (F6-14). Vurderingskladder auditlogges ikke (F6-12).
ACTION_RISK_CREATED = "risk.created"
ACTION_RISK_UPDATED = "risk.updated"
ACTION_RISK_ACTIVATED = "risk.activated"
ACTION_RISK_STATUS_CHANGED = "risk.status_changed"
ACTION_RISK_CLOSED = "risk.closed"
ACTION_RISK_REOPENED = "risk.reopened"
ACTION_RISK_DELETED = "risk.deleted"
ACTION_RISK_RESTORED = "risk.restored"
OBJECT_RISK = "risk"
ACTION_RISK_ASSESSMENT_SAVED = "risk_assessment.saved"
OBJECT_RISK_ASSESSMENT = "risk_assessment"
