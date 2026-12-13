"""Vurderingshistorik og vurderingskladder (02 `risk_assessments`, `risk_assessment_values`,
`assessment_target_actions`, `assessment_drafts`).

Gemte vurderinger er append-only: kun INSERT (ASM-004). `version_no` tildeles af
`assign_assessment_version()`, `zone` af `set_assessment_zone()` og `score` er genereret.
Kladder har `row_version` og opdateres med CAS (ADR-0001).
"""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import delete, insert, literal, select, tuple_

from app.infrastructure.db.enums import AssessmentType, UnitType, UserStatus
from app.infrastructure.db.models import (
    AssessmentDraft,
    AssessmentTargetAction,
    MitigatingAction,
    OrganizationalUnit,
    RiskAssessment,
    RiskAssessmentValue,
    User,
)
from app.infrastructure.db.repositories.risks import (
    RatingRecord,
    UserRecord,
    effective_matrix_version,
    rating_from_row,
    values_select,
)
from app.infrastructure.db.repositories.units import UnitRefRecord
from app.infrastructure.db.repository import CasResult, TenantRepository
from app.infrastructure.db.tenant_session import TenantSession


@dataclass(frozen=True, slots=True)
class RatingInput:
    probability: int
    impact: int
    rationale: str


@dataclass(frozen=True, slots=True)
class AssessmentRecord:
    id: uuid.UUID
    risk_id: uuid.UUID
    unit: UnitRefRecord
    version_no: int
    matrix_version_id: uuid.UUID
    assessed_at: datetime
    assessed_by: UserRecord
    values: Mapping[AssessmentType, RatingRecord]
    target_action_ids: Sequence[uuid.UUID]


@dataclass(frozen=True, slots=True)
class PartialRating:
    probability: int | None
    impact: int | None
    rationale: str | None

    @property
    def is_empty(self) -> bool:
        return self.probability is None and self.impact is None and self.rationale is None


@dataclass(frozen=True, slots=True)
class DraftRecord:
    id: uuid.UUID
    risk_id: uuid.UUID
    unit_id: uuid.UUID
    matrix_version_id: uuid.UUID
    version: int
    inherent: PartialRating | None
    residual: PartialRating | None
    target: PartialRating | None
    updated_at: datetime
    updated_by: UserRecord


_KINDS = ("inherent", "residual", "target")


def _user(row: Any) -> UserRecord:
    return UserRecord(
        id=row.user_id,
        display_name=row.user_display_name,
        email=row.user_email,
        is_active=UserStatus(row.user_status) == UserStatus.ACTIVE,
    )


class AssessmentRepository:
    def __init__(self, tx: TenantSession) -> None:
        self._tx = tx

    @property
    def _tenant_id(self) -> uuid.UUID:
        return self._tx.scope.tenant_id

    # ------------------------------------------------------------------ matrix og handlinger

    async def effective_matrix_version_id(self, unit_id: uuid.UUID) -> uuid.UUID | None:
        """MAT-011–MAT-014: den gældende matrixversion for enheden (rettet funktion, F5-13)."""
        stmt = select(effective_matrix_version(literal(self._tenant_id), literal(unit_id)))
        result: uuid.UUID | None = await self._tx.session.scalar(stmt)
        return result

    async def action_ids_for_risk(
        self, risk_id: uuid.UUID, action_ids: Sequence[uuid.UUID]
    ) -> set[uuid.UUID]:
        if not action_ids:
            return set()
        rows = await self._tx.session.scalars(
            select(MitigatingAction.id).where(
                MitigatingAction.tenant_id == self._tenant_id,
                MitigatingAction.risk_id == risk_id,
                MitigatingAction.id.in_(list(action_ids)),
            )
        )
        return set(rows)

    # ------------------------------------------------------------------ gemte vurderinger

    async def create(
        self,
        *,
        risk_id: uuid.UUID,
        unit_id: uuid.UUID,
        matrix_version_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        values: Mapping[AssessmentType, RatingInput],
        target_action_ids: Sequence[uuid.UUID],
    ) -> uuid.UUID:
        """Ny uforanderlig version (ASM-002–ASM-005). Fuldstændighed kontrolleres deferred."""
        assessment_id = (
            await self._tx.session.execute(
                insert(RiskAssessment)
                .values(
                    tenant_id=self._tenant_id,
                    risk_id=risk_id,
                    unit_id=unit_id,
                    matrix_version_id=matrix_version_id,
                    assessed_by=actor_user_id,
                )
                .returning(RiskAssessment.id)
            )
        ).scalar_one()
        await self._tx.session.execute(
            insert(RiskAssessmentValue),
            [
                {
                    "tenant_id": self._tenant_id,
                    "assessment_id": assessment_id,
                    "assessment_type": kind,
                    "probability": rating.probability,
                    "impact": rating.impact,
                    "rationale": rating.rationale,
                }
                for kind, rating in values.items()
            ],
        )
        if target_action_ids:
            await self._tx.session.execute(
                insert(AssessmentTargetAction),
                [
                    {
                        "tenant_id": self._tenant_id,
                        "assessment_id": assessment_id,
                        "action_id": action_id,
                        "linked_by": actor_user_id,
                    }
                    for action_id in target_action_ids
                ],
            )
        return assessment_id

    def _assessments(self) -> Any:
        a = RiskAssessment
        return select(
            a.id,
            a.tenant_id,
            a.risk_id,
            a.unit_id,
            a.version_no,
            a.matrix_version_id,
            a.assessed_at,
            a.assessed_by,
        ).where(a.tenant_id == self._tenant_id)

    async def _load(self, assessment_rows: Sequence[Any]) -> list[AssessmentRecord]:
        if not assessment_rows:
            return []
        ids = [row.id for row in assessment_rows]
        sub = self._assessments().where(RiskAssessment.id.in_(ids)).subquery("selected")
        value_rows = (await self._tx.session.execute(values_select(sub))).all()
        values: dict[uuid.UUID, dict[AssessmentType, RatingRecord]] = {}
        for row in value_rows:
            values.setdefault(row.id, {})[AssessmentType(row.assessment_type)] = rating_from_row(
                row
            )
        action_rows = (
            await self._tx.session.execute(
                select(AssessmentTargetAction.assessment_id, AssessmentTargetAction.action_id)
                .where(
                    AssessmentTargetAction.tenant_id == self._tenant_id,
                    AssessmentTargetAction.assessment_id.in_(ids),
                )
                .order_by(AssessmentTargetAction.action_id)
            )
        ).all()
        actions: dict[uuid.UUID, list[uuid.UUID]] = {}
        for row in action_rows:
            actions.setdefault(row.assessment_id, []).append(row.action_id)
        return [
            AssessmentRecord(
                id=row.id,
                risk_id=row.risk_id,
                unit=UnitRefRecord(
                    id=row.unit_id,
                    unit_type=UnitType(row.unit_type),
                    code=row.unit_code,
                    name=row.unit_name,
                ),
                version_no=row.version_no,
                matrix_version_id=row.matrix_version_id,
                assessed_at=row.assessed_at,
                assessed_by=_user(row),
                values=values.get(row.id, {}),
                target_action_ids=tuple(actions.get(row.id, [])),
            )
            for row in assessment_rows
        ]

    def _detail_select(self) -> Any:
        a, u = RiskAssessment, OrganizationalUnit
        return (
            select(
                a.id,
                a.risk_id,
                a.unit_id,
                a.version_no,
                a.matrix_version_id,
                a.assessed_at,
                u.unit_type,
                u.code.label("unit_code"),
                u.name.label("unit_name"),
                User.id.label("user_id"),
                User.display_name.label("user_display_name"),
                User.email.label("user_email"),
                User.status.label("user_status"),
            )
            .join(u, (u.tenant_id == a.tenant_id) & (u.id == a.unit_id))
            .join(User, (User.tenant_id == a.tenant_id) & (User.id == a.assessed_by))
            .where(a.tenant_id == self._tenant_id)
        )

    async def get(self, assessment_id: uuid.UUID) -> AssessmentRecord | None:
        rows = (
            await self._tx.session.execute(
                self._detail_select().where(RiskAssessment.id == assessment_id)
            )
        ).all()
        loaded = await self._load(rows)
        return loaded[0] if loaded else None

    async def current(self, risk_id: uuid.UUID, unit_id: uuid.UUID) -> AssessmentRecord | None:
        """ASM-006: den senest gemte version for (risiko, enhed)."""
        a = RiskAssessment
        rows = (
            await self._tx.session.execute(
                self._detail_select()
                .where(a.risk_id == risk_id, a.unit_id == unit_id)
                .order_by(a.version_no.desc())
                .limit(1)
            )
        ).all()
        loaded = await self._load(rows)
        return loaded[0] if loaded else None

    async def history(
        self,
        risk_id: uuid.UUID,
        unit_id: uuid.UUID | None,
        limit: int,
        after: tuple[datetime, uuid.UUID] | None,
    ) -> list[AssessmentRecord]:
        """UX-013: nyeste først; keyset (assessed_at, id)."""
        a = RiskAssessment
        stmt = self._detail_select().where(a.risk_id == risk_id)
        if unit_id is not None:
            stmt = stmt.where(a.unit_id == unit_id)
        if after is not None:
            stmt = stmt.where(
                tuple_(a.assessed_at, a.id) < tuple_(literal(after[0]), literal(after[1]))
            )
        stmt = stmt.order_by(a.assessed_at.desc(), a.id.desc()).limit(limit + 1)
        rows = (await self._tx.session.execute(stmt)).all()
        return await self._load(rows)

    # ------------------------------------------------------------------ kladder

    async def get_draft(self, risk_id: uuid.UUID, unit_id: uuid.UUID) -> DraftRecord | None:
        d = AssessmentDraft
        row = (
            await self._tx.session.execute(
                select(
                    d,
                    User.id.label("user_id"),
                    User.display_name.label("user_display_name"),
                    User.email.label("user_email"),
                    User.status.label("user_status"),
                )
                .join(User, (User.tenant_id == d.tenant_id) & (User.id == d.updated_by))
                .where(d.tenant_id == self._tenant_id, d.risk_id == risk_id, d.unit_id == unit_id)
            )
        ).first()
        if row is None:
            return None
        draft: AssessmentDraft = row[0]

        def part(kind: str) -> PartialRating | None:
            rating = PartialRating(
                probability=getattr(draft, f"{kind}_probability"),
                impact=getattr(draft, f"{kind}_impact"),
                rationale=getattr(draft, f"{kind}_rationale"),
            )
            return None if rating.is_empty else rating

        return DraftRecord(
            id=draft.id,
            risk_id=draft.risk_id,
            unit_id=draft.unit_id,
            matrix_version_id=draft.matrix_version_id,
            version=int(draft.row_version),
            inherent=part("inherent"),
            residual=part("residual"),
            target=part("target"),
            updated_at=draft.updated_at,
            updated_by=_user(row),
        )

    @staticmethod
    def draft_values(
        matrix_version_id: uuid.UUID,
        ratings: Mapping[str, PartialRating | None],
        actor_user_id: uuid.UUID,
    ) -> dict[str, Any]:
        """Fuld erstatning (F6-12): manglende type/felt bliver NULL."""
        values: dict[str, Any] = {
            "matrix_version_id": matrix_version_id,
            "updated_by": actor_user_id,
        }
        for kind in _KINDS:
            rating = ratings.get(kind)
            values[f"{kind}_probability"] = rating.probability if rating else None
            values[f"{kind}_impact"] = rating.impact if rating else None
            values[f"{kind}_rationale"] = rating.rationale if rating else None
        return values

    async def insert_draft(
        self, risk_id: uuid.UUID, unit_id: uuid.UUID, values: Mapping[str, Any]
    ) -> None:
        await self._tx.session.execute(
            insert(AssessmentDraft).values(
                tenant_id=self._tenant_id, risk_id=risk_id, unit_id=unit_id, **values
            )
        )

    async def update_draft(
        self, draft_id: uuid.UUID, expected_version: int, values: Mapping[str, Any]
    ) -> CasResult:
        return await TenantRepository(self._tx, AssessmentDraft).update_if_version(
            draft_id, expected_version, values
        )

    async def delete_draft(self, draft_id: uuid.UUID, expected_version: int) -> bool:
        """Atomisk CAS-sletning; False = versionen matcher ikke (eller kladden er væk)."""
        d = AssessmentDraft
        deleted = await self._tx.session.scalar(
            delete(d)
            .where(
                d.tenant_id == self._tenant_id,
                d.id == draft_id,
                d.row_version == expected_version,
            )
            .returning(d.id)
        )
        return deleted is not None
