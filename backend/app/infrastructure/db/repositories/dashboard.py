"""Read models til dashboardet (UX-004; 01 §14; CR-2026-12-13-fase8-dashboard-audit).

Grundlaget er altid enhedens **ejede**, aktiverede og ikke-slettede risici
(`reportable_risk_criteria()`, F6-15/F8-02). Tilknyttede risici indgår aldrig (UX-A20). Aktuel
farve slås op i cellen for enhedens gældende matrix via `effective_matrix_version_id()` (F5-13);
den gemte snapshotzone ændres ikke (MAT-021). Hver risiko optræder højst én gang pr. fordeling,
fordi der vælges præcis én (seneste) vurdering pr. (risiko, ejerenhed).
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from sqlalchemy import ColumnElement, func, literal, or_, select

from app.infrastructure.db.enums import (
    ActionScope,
    ActionStatus,
    AssessmentType,
    RiskStatus,
    RiskZone,
    UserStatus,
)
from app.infrastructure.db.models import (
    MatrixCell,
    MitigatingAction,
    Risk,
    RiskAssessment,
    RiskAssessmentValue,
    User,
)
from app.infrastructure.db.repositories.risks import (
    UserRecord,
    effective_matrix_version,
    reportable_risk_criteria,
)
from app.infrastructure.db.tenant_session import TenantSession

_OPEN_ACTIONS = (ActionStatus.NOT_STARTED, ActionStatus.IN_PROGRESS)


@dataclass(frozen=True, slots=True)
class MarkerRecord:
    risk_id: uuid.UUID
    business_id: str
    title: str
    probability: int
    impact: int
    current_zone: RiskZone


@dataclass(frozen=True, slots=True)
class DueActionRecord:
    id: uuid.UUID
    risk_id: uuid.UUID
    business_id: str
    description: str
    status: ActionStatus
    deadline: date
    responsible: UserRecord | None


@dataclass(frozen=True, slots=True)
class DueReviewRecord:
    risk_id: uuid.UUID
    business_id: str
    title: str
    next_review_date: date
    last_assessed_at: datetime | None


class DashboardRepository:
    def __init__(self, tx: TenantSession) -> None:
        self._tx = tx

    @property
    def _tenant_id(self) -> uuid.UUID:
        return self._tx.scope.tenant_id

    def _owned(self, unit_id: uuid.UUID) -> list[ColumnElement[bool]]:
        """F8-02: ejede, aktiverede, ikke-slettede risici i enheden."""
        return [
            Risk.tenant_id == self._tenant_id,
            Risk.owner_unit_id == unit_id,
            *reportable_risk_criteria(),
        ]

    def _active(self, unit_id: uuid.UUID) -> list[ColumnElement[bool]]:
        """DSH-011: aktiv matrix, farvefordeling og forfald udelader lukkede risici."""
        return [*self._owned(unit_id), Risk.status != RiskStatus.CLOSED]

    async def effective_matrix_version_id(self, unit_id: uuid.UUID) -> uuid.UUID | None:
        stmt = select(effective_matrix_version(literal(self._tenant_id), literal(unit_id)))
        result: uuid.UUID | None = await self._tx.session.scalar(stmt)
        return result

    async def risk_status_counts(self, unit_id: uuid.UUID) -> dict[RiskStatus, int]:
        stmt = select(Risk.status, func.count()).where(*self._owned(unit_id)).group_by(Risk.status)
        rows = (await self._tx.session.execute(stmt)).all()
        return {RiskStatus(status): int(count) for status, count in rows}

    async def markers(
        self, unit_id: uuid.UUID, assessment_type: AssessmentType, matrix_version_id: uuid.UUID
    ) -> list[MarkerRecord]:
        """Aktive risici med den valgte vurderingstype fra ejerens seneste vurdering (DSH-006)."""
        a = RiskAssessment
        latest = (
            select(a.id, a.tenant_id, a.risk_id)
            .join(Risk, (Risk.tenant_id == a.tenant_id) & (Risk.id == a.risk_id))
            .where(*self._active(unit_id), a.tenant_id == self._tenant_id, a.unit_id == unit_id)
            .distinct(a.risk_id)
            .order_by(a.risk_id, a.version_no.desc())
            .subquery("latest")
        )
        v = RiskAssessmentValue
        cell = MatrixCell
        stmt = (
            select(
                Risk.id,
                Risk.business_id,
                Risk.title,
                v.probability,
                v.impact,
                cell.zone,
            )
            .join(latest, (latest.c.tenant_id == Risk.tenant_id) & (latest.c.risk_id == Risk.id))
            .join(v, (v.tenant_id == latest.c.tenant_id) & (v.assessment_id == latest.c.id))
            .join(
                cell,
                (cell.tenant_id == v.tenant_id)
                & (cell.matrix_version_id == matrix_version_id)
                & (cell.probability == v.probability)
                & (cell.impact == v.impact),
            )
            .where(Risk.tenant_id == self._tenant_id, v.assessment_type == assessment_type)
            .order_by(Risk.business_id, Risk.id)
        )
        rows = (await self._tx.session.execute(stmt)).all()
        return [
            MarkerRecord(
                risk_id=row.id,
                business_id=row.business_id,
                title=row.title,
                probability=row.probability,
                impact=row.impact,
                current_zone=RiskZone(row.zone),
            )
            for row in rows
        ]

    def _action_scope(self, unit_id: uuid.UUID) -> ColumnElement[bool]:
        """F8-04: fælles handlinger og den valgte enheds egne lokale handlinger."""
        return or_(
            MitigatingAction.scope == ActionScope.COMMON,
            (MitigatingAction.scope == ActionScope.LOCAL) & (MitigatingAction.unit_id == unit_id),
        )

    async def action_status_counts(self, unit_id: uuid.UUID) -> dict[ActionStatus, int]:
        m = MitigatingAction
        stmt = (
            select(m.status, func.count())
            .join(Risk, (Risk.tenant_id == m.tenant_id) & (Risk.id == m.risk_id))
            .where(
                *self._owned(unit_id), m.tenant_id == self._tenant_id, self._action_scope(unit_id)
            )
            .group_by(m.status)
        )
        rows = (await self._tx.session.execute(stmt)).all()
        return {ActionStatus(status): int(count) for status, count in rows}

    async def due_actions(self, unit_id: uuid.UUID) -> list[DueActionRecord]:
        """F8-05: åbne handlinger på aktive risici (bruger `ix_actions_dashboard`)."""
        m = MitigatingAction
        stmt = (
            select(
                m.id,
                m.risk_id,
                Risk.business_id,
                m.description,
                m.status,
                m.deadline,
                User.id.label("user_id"),
                User.display_name,
                User.email,
                User.status.label("user_status"),
            )
            .join(Risk, (Risk.tenant_id == m.tenant_id) & (Risk.id == m.risk_id))
            .outerjoin(User, (User.tenant_id == m.tenant_id) & (User.id == m.responsible_user_id))
            .where(
                *self._active(unit_id),
                m.tenant_id == self._tenant_id,
                m.status.in_(_OPEN_ACTIONS),
                self._action_scope(unit_id),
            )
        )
        rows = (await self._tx.session.execute(stmt)).all()
        return [
            DueActionRecord(
                id=row.id,
                risk_id=row.risk_id,
                business_id=row.business_id,
                description=row.description,
                status=ActionStatus(row.status),
                deadline=row.deadline,
                responsible=_user(row),
            )
            for row in rows
        ]

    async def due_reviews(self, unit_id: uuid.UUID) -> list[DueReviewRecord]:
        """F8-05: aktive risici med næste revurdering; seneste vurdering fra ejerenheden."""
        a = RiskAssessment
        last_assessed = (
            select(func.max(a.assessed_at))
            .where(a.tenant_id == Risk.tenant_id, a.risk_id == Risk.id, a.unit_id == unit_id)
            .scalar_subquery()
        )
        stmt = select(
            Risk.id,
            Risk.business_id,
            Risk.title,
            Risk.next_review_date,
            last_assessed.label("last_assessed_at"),
        ).where(*self._active(unit_id), Risk.next_review_date.is_not(None))
        rows = (await self._tx.session.execute(stmt)).all()
        return [
            DueReviewRecord(
                risk_id=row.id,
                business_id=row.business_id,
                title=row.title,
                next_review_date=row.next_review_date,
                last_assessed_at=row.last_assessed_at,
            )
            for row in rows
        ]


def _user(row: Any) -> UserRecord | None:
    if row.user_id is None:
        return None
    return UserRecord(
        id=row.user_id,
        display_name=row.display_name,
        email=row.email,
        is_active=UserStatus(row.user_status) == UserStatus.ACTIVE,
    )
