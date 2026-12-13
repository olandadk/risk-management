"""Snapshotforespørgsler til PDF/PPTX-rapporten (01 §18; F10-05, F10-08, F10-09).

Grundlaget er enhedens **ejede**, aktiverede og ikke-slettede risici inkl. lukkede
(`reportable_risk_criteria()`, REP-002/003, DEL-003). Tilknyttede risici og et programs
projektrisici indgår aldrig (LNK-006/012). Alle data hentes i få bulkforespørgsler i samme
transaktion; aktuel zone slås op i cellen for enhedens gældende matrix (DSH-010, MAT-021).
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import aliased

from app.domain.reports import ReportAction, ReportRating, ReportRisk, sort_risks
from app.infrastructure.db.enums import ActionScope
from app.infrastructure.db.models import (
    MatrixCell,
    MitigatingAction,
    Risk,
    RiskAssessment,
    RiskAssessmentValue,
    RiskCategory,
    RiskObjective,
    User,
)
from app.infrastructure.db.repositories.risks import reportable_risk_criteria
from app.infrastructure.db.tenant_session import TenantSession

_TYPE_ORDER = {"INHERENT": 0, "RESIDUAL": 1, "TARGET": 2}


@dataclass(frozen=True, slots=True)
class _LatestAssessment:
    id: uuid.UUID
    version_no: int
    assessed_at: datetime
    assessed_by: str | None


@dataclass(frozen=True, slots=True)
class _RiskRow:
    id: uuid.UUID
    business_id: str
    title: str
    status: str
    objective: str | None
    risk_event: str | None
    cause: str | None
    consequence: str | None
    category: str | None
    parent_category: str | None
    owner: str | None
    next_review_date: date | None
    closed_at: datetime | None
    closure_reason: str | None


class ReportRepository:
    def __init__(self, tx: TenantSession) -> None:
        self._tx = tx

    @property
    def _tenant_id(self) -> uuid.UUID:
        return self._tx.scope.tenant_id

    def _owned(self, unit_id: uuid.UUID) -> list[object]:
        return [
            Risk.tenant_id == self._tenant_id,
            Risk.owner_unit_id == unit_id,
            *reportable_risk_criteria(),
        ]

    async def count(self, unit_id: uuid.UUID) -> int:
        stmt = select(func.count()).select_from(Risk).where(*self._owned(unit_id))  # type: ignore[arg-type]
        return int(await self._tx.session.scalar(stmt) or 0)

    async def risks(
        self, unit_id: uuid.UUID, matrix_version_id: uuid.UUID
    ) -> tuple[ReportRisk, ...]:
        rows = await self._risk_rows(unit_id)
        if not rows:
            return ()
        ids = [row.id for row in rows]
        latest = await self._latest_assessments(unit_id, ids)
        ratings = await self._ratings([a.id for a in latest.values()], matrix_version_id)
        actions = await self._actions(unit_id, ids)
        risks = []
        for row in rows:
            assessment = latest.get(row.id)
            risks.append(
                ReportRisk(
                    business_id=row.business_id,
                    title=row.title,
                    status=row.status,
                    objective=row.objective,
                    risk_event=row.risk_event,
                    cause=row.cause,
                    consequence=row.consequence,
                    category=row.category,
                    parent_category=row.parent_category,
                    owner=row.owner,
                    ratings=ratings.get(assessment.id, ()) if assessment else (),
                    actions=tuple(actions.get(row.id, ())),
                    last_assessed_at=assessment.assessed_at if assessment else None,
                    last_assessment_version=assessment.version_no if assessment else None,
                    last_assessed_by=assessment.assessed_by if assessment else None,
                    next_review_date=row.next_review_date,
                    closed_at=row.closed_at,
                    closure_reason=row.closure_reason,
                )
            )
        return sort_risks(risks)

    async def _risk_rows(self, unit_id: uuid.UUID) -> list[_RiskRow]:
        parent = aliased(RiskCategory)
        owner = aliased(User)
        o, c = RiskObjective, RiskCategory
        stmt = (
            select(
                Risk.id,
                Risk.business_id,
                Risk.title,
                Risk.status,
                Risk.risk_event,
                Risk.cause,
                Risk.consequence,
                Risk.next_review_date,
                Risk.closed_at,
                Risk.closure_reason,
                o.name.label("objective"),
                c.name.label("category"),
                parent.name.label("parent_category"),
                owner.display_name.label("owner"),
            )
            .outerjoin(o, (o.tenant_id == Risk.tenant_id) & (o.id == Risk.risk_objective_id))
            .outerjoin(c, (c.tenant_id == Risk.tenant_id) & (c.id == Risk.risk_category_id))
            .outerjoin(
                parent, (parent.tenant_id == c.tenant_id) & (parent.id == c.parent_category_id)
            )
            .outerjoin(
                owner, (owner.tenant_id == Risk.tenant_id) & (owner.id == Risk.owner_user_id)
            )
            .where(*self._owned(unit_id))  # type: ignore[arg-type]
        )
        rows = (await self._tx.session.execute(stmt)).all()
        return [
            _RiskRow(
                id=row.id,
                business_id=row.business_id,
                title=row.title,
                status=str(row.status).upper(),
                objective=row.objective,
                risk_event=row.risk_event,
                cause=row.cause,
                consequence=row.consequence,
                category=row.category,
                parent_category=row.parent_category,
                owner=row.owner,
                next_review_date=row.next_review_date,
                closed_at=row.closed_at,
                closure_reason=row.closure_reason,
            )
            for row in rows
        ]

    async def _latest_assessments(
        self, unit_id: uuid.UUID, risk_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, _LatestAssessment]:
        """Ejerenhedens seneste gemte vurdering pr. risiko (»seneste vurdering«, 01 §18.3)."""
        a = RiskAssessment
        stmt = (
            select(a.risk_id, a.id, a.version_no, a.assessed_at, User.display_name)
            .outerjoin(User, (User.tenant_id == a.tenant_id) & (User.id == a.assessed_by))
            .where(a.tenant_id == self._tenant_id, a.unit_id == unit_id, a.risk_id.in_(risk_ids))
            .distinct(a.risk_id)
            .order_by(a.risk_id, a.version_no.desc())
        )
        rows = (await self._tx.session.execute(stmt)).all()
        return {
            row.risk_id: _LatestAssessment(
                id=row.id,
                version_no=int(row.version_no),
                assessed_at=row.assessed_at,
                assessed_by=row.display_name,
            )
            for row in rows
        }

    async def _ratings(
        self, assessment_ids: list[uuid.UUID], matrix_version_id: uuid.UUID
    ) -> dict[uuid.UUID, tuple[ReportRating, ...]]:
        if not assessment_ids:
            return {}
        v, cell = RiskAssessmentValue, MatrixCell
        stmt = (
            select(
                v.assessment_id,
                v.assessment_type,
                v.probability,
                v.impact,
                v.score,
                v.rationale,
                cell.zone,
            )
            .join(
                cell,
                (cell.tenant_id == v.tenant_id)
                & (cell.matrix_version_id == matrix_version_id)
                & (cell.probability == v.probability)
                & (cell.impact == v.impact),
            )
            .where(v.tenant_id == self._tenant_id, v.assessment_id.in_(assessment_ids))
        )
        grouped: dict[uuid.UUID, list[ReportRating]] = defaultdict(list)
        for row in (await self._tx.session.execute(stmt)).all():
            grouped[row.assessment_id].append(
                ReportRating(
                    assessment_type=str(row.assessment_type).upper(),
                    probability=int(row.probability),
                    impact=int(row.impact),
                    score=int(row.score),
                    zone=str(row.zone).upper(),
                    rationale=row.rationale,
                )
            )
        return {
            key: tuple(sorted(values, key=lambda r: _TYPE_ORDER[r.assessment_type]))
            for key, values in grouped.items()
        }

    async def _actions(
        self, unit_id: uuid.UUID, risk_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, list[ReportAction]]:
        """F8-04-scope: fælles handlinger og enhedens egne lokale handlinger."""
        m = MitigatingAction
        stmt = (
            select(
                m.risk_id,
                m.description,
                m.deadline,
                m.status,
                m.expected_effect,
                User.display_name,
            )
            .outerjoin(User, (User.tenant_id == m.tenant_id) & (User.id == m.responsible_user_id))
            .where(
                m.tenant_id == self._tenant_id,
                m.risk_id.in_(risk_ids),
                or_(
                    m.scope == ActionScope.COMMON,
                    (m.scope == ActionScope.LOCAL) & (m.unit_id == unit_id),
                ),
            )
            .order_by(m.risk_id, m.deadline, m.created_at, m.id)
        )
        grouped: dict[uuid.UUID, list[ReportAction]] = defaultdict(list)
        for row in (await self._tx.session.execute(stmt)).all():
            grouped[row.risk_id].append(
                ReportAction(
                    description=row.description,
                    responsible=row.display_name,
                    deadline=row.deadline,
                    status=str(row.status).upper(),
                    expected_effect=row.expected_effect,
                )
            )
        return grouped
