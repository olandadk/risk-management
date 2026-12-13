"""Dashboard (UX-004; 01 §14 DSH-001–DSH-011, FOL-003, ACT-007; F8-01–F8-07).

Kun læsning. Adgang = enheden er synlig for kalderen (F4-05/F8-01), ellers 404. Alle tal
beregnes for enhedens egne, aktiverede og ikke-slettede risici (F8-02).
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from app.application.tenant_context import TenantContextFactory
from app.application.units import load_visible_unit
from app.domain.dashboard import due_counts, due_sort_key
from app.domain.identity import EntraIdentity
from app.domain.risks import NoEffectiveMatrixError
from app.infrastructure.db.enums import ActionStatus, AssessmentType, RiskStatus, RiskZone, UnitType
from app.infrastructure.db.repositories.dashboard import (
    DashboardRepository,
    DueActionRecord,
    DueReviewRecord,
    MarkerRecord,
)
from app.infrastructure.db.repositories.units import UnitRecord


@dataclass(frozen=True, slots=True)
class DashboardSummaryRecord:
    unit: UnitRecord
    assessment_type: AssessmentType
    color_counts: dict[RiskZone, int]
    risk_status_counts: dict[RiskStatus, int]
    action_status_counts: dict[ActionStatus, int]
    overdue_actions: int
    upcoming_actions: int
    overdue_reviews: int
    upcoming_reviews: int


@dataclass(frozen=True, slots=True)
class DashboardMatrixRecord:
    assessment_type: AssessmentType
    matrix_version_id: uuid.UUID
    markers: list[MarkerRecord]


def dashboard_today() -> datetime:
    """Dags dato følger `isReviewOverdue` (UTC, F6-08)."""
    return datetime.now(UTC)


class DashboardService:
    def __init__(self, contexts: TenantContextFactory) -> None:
        self._contexts = contexts

    async def summary(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        unit_type: UnitType,
        unit_id: uuid.UUID,
        assessment_type: AssessmentType,
    ) -> DashboardSummaryRecord:
        today = dashboard_today().date()
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            unit = await load_visible_unit(tx, principal, unit_type, unit_id)
            repo = DashboardRepository(tx)
            matrix_version_id = await repo.effective_matrix_version_id(unit.id)
            if matrix_version_id is None:
                raise NoEffectiveMatrixError()
            markers = await repo.markers(unit.id, assessment_type, matrix_version_id)
            risk_statuses = await repo.risk_status_counts(unit.id)
            action_statuses = await repo.action_status_counts(unit.id)
            actions = due_counts((a.deadline for a in await repo.due_actions(unit.id)), today)
            reviews = due_counts(
                (r.next_review_date for r in await repo.due_reviews(unit.id)), today
            )
        colors: dict[RiskZone, int] = {}
        for marker in markers:
            colors[marker.current_zone] = colors.get(marker.current_zone, 0) + 1
        return DashboardSummaryRecord(
            unit=unit,
            assessment_type=assessment_type,
            color_counts=colors,
            risk_status_counts=risk_statuses,
            action_status_counts=action_statuses,
            overdue_actions=actions.overdue,
            upcoming_actions=actions.upcoming,
            overdue_reviews=reviews.overdue,
            upcoming_reviews=reviews.upcoming,
        )

    async def matrix(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        unit_type: UnitType,
        unit_id: uuid.UUID,
        assessment_type: AssessmentType,
    ) -> DashboardMatrixRecord:
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            unit = await load_visible_unit(tx, principal, unit_type, unit_id)
            repo = DashboardRepository(tx)
            matrix_version_id = await repo.effective_matrix_version_id(unit.id)
            if matrix_version_id is None:
                raise NoEffectiveMatrixError()
            markers = await repo.markers(unit.id, assessment_type, matrix_version_id)
        return DashboardMatrixRecord(
            assessment_type=assessment_type, matrix_version_id=matrix_version_id, markers=markers
        )

    async def actions_due(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        unit_type: UnitType,
        unit_id: uuid.UUID,
    ) -> list[DueActionRecord]:
        today = dashboard_today().date()
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            unit = await load_visible_unit(tx, principal, unit_type, unit_id)
            items = await DashboardRepository(tx).due_actions(unit.id)
        return sorted(
            items, key=lambda a: due_sort_key(a.deadline, today, a.business_id, str(a.id))
        )

    async def reviews_due(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        unit_type: UnitType,
        unit_id: uuid.UUID,
    ) -> list[DueReviewRecord]:
        today = dashboard_today().date()
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            unit = await load_visible_unit(tx, principal, unit_type, unit_id)
            items = await DashboardRepository(tx).due_reviews(unit.id)
        return sorted(
            items,
            key=lambda r: due_sort_key(r.next_review_date, today, r.business_id, str(r.risk_id)),
        )
