"""Mitigerende handlinger (02 `mitigating_actions`, `action_unit_links`).

Historik (`mitigating_action_history`) skrives af triggeren `record_action_history()` ved
oprettelse og hver ændring af beskrivelse, ansvarlig, deadline, status og effekt (ACT-005).
`version` = `row_version` (ADR-0001). Handlinger slettes aldrig; de annulleres (ACT-008).
"""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from sqlalchemy import delete, insert, literal, select, tuple_
from sqlalchemy.orm import aliased

from app.infrastructure.db.enums import ActionScope, ActionStatus, UnitType, UserStatus
from app.infrastructure.db.models import (
    ActionUnitLink,
    MitigatingAction,
    OrganizationalUnit,
    UnitMembership,
    User,
)
from app.infrastructure.db.repositories.risks import UserRecord
from app.infrastructure.db.repositories.units import UnitRefRecord
from app.infrastructure.db.repository import CasResult, TenantRepository
from app.infrastructure.db.tenant_session import TenantSession

_UPDATABLE = frozenset(
    {
        "description",
        "responsible_user_id",
        "deadline",
        "status",
        "expected_effect",
        "completed_at",
        "updated_by",
    }
)


@dataclass(frozen=True, slots=True)
class ActionRecord:
    id: uuid.UUID
    risk_id: uuid.UUID
    scope: ActionScope
    local_unit: UnitRefRecord | None
    description: str
    responsible: UserRecord
    deadline: date
    status: ActionStatus
    expected_effect: str
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    version: int
    relevant_unit_ids: Sequence[uuid.UUID] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class NewAction:
    risk_id: uuid.UUID
    scope: ActionScope
    unit_id: uuid.UUID | None
    description: str
    responsible_user_id: uuid.UUID
    deadline: date
    status: ActionStatus
    expected_effect: str
    completed_at: datetime | None


_Responsible = aliased(User, name="responsible_user")
_LocalUnit = aliased(OrganizationalUnit, name="local_unit")


class ActionRepository:
    def __init__(self, tx: TenantSession) -> None:
        self._tx = tx
        self._base = TenantRepository(tx, MitigatingAction)

    @property
    def _tenant_id(self) -> uuid.UUID:
        return self._tx.scope.tenant_id

    def _select(self) -> Any:
        a = MitigatingAction
        return (
            select(
                a.id,
                a.risk_id,
                a.scope,
                a.description,
                a.deadline,
                a.status,
                a.expected_effect,
                a.completed_at,
                a.created_at,
                a.updated_at,
                a.row_version,
                _Responsible.id.label("user_id"),
                _Responsible.display_name.label("user_display_name"),
                _Responsible.email.label("user_email"),
                _Responsible.status.label("user_status"),
                _LocalUnit.id.label("unit_id"),
                _LocalUnit.unit_type.label("unit_type"),
                _LocalUnit.code.label("unit_code"),
                _LocalUnit.name.label("unit_name"),
            )
            .join(
                _Responsible,
                (_Responsible.tenant_id == a.tenant_id)
                & (_Responsible.id == a.responsible_user_id),
            )
            .outerjoin(
                _LocalUnit, (_LocalUnit.tenant_id == a.tenant_id) & (_LocalUnit.id == a.unit_id)
            )
            .where(a.tenant_id == self._tenant_id)
        )

    @staticmethod
    def _record(row: Any, relevant: Sequence[uuid.UUID]) -> ActionRecord:
        local = (
            UnitRefRecord(
                id=row.unit_id,
                unit_type=UnitType(row.unit_type),
                code=row.unit_code,
                name=row.unit_name,
            )
            if row.unit_id is not None
            else None
        )
        return ActionRecord(
            id=row.id,
            risk_id=row.risk_id,
            scope=ActionScope(row.scope),
            local_unit=local,
            description=row.description,
            responsible=UserRecord(
                id=row.user_id,
                display_name=row.user_display_name,
                email=row.user_email,
                is_active=UserStatus(row.user_status) == UserStatus.ACTIVE,
            ),
            deadline=row.deadline,
            status=ActionStatus(row.status),
            expected_effect=row.expected_effect,
            completed_at=row.completed_at,
            created_at=row.created_at,
            updated_at=row.updated_at,
            version=int(row.row_version),
            relevant_unit_ids=tuple(relevant),
        )

    async def _relevant(self, action_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, list[uuid.UUID]]:
        if not action_ids:
            return {}
        rows = (
            await self._tx.session.execute(
                select(ActionUnitLink.action_id, ActionUnitLink.unit_id)
                .where(
                    ActionUnitLink.tenant_id == self._tenant_id,
                    ActionUnitLink.action_id.in_(action_ids),
                )
                .order_by(ActionUnitLink.action_id, ActionUnitLink.unit_id)
            )
        ).all()
        grouped: dict[uuid.UUID, list[uuid.UUID]] = {}
        for row in rows:
            grouped.setdefault(row.action_id, []).append(row.unit_id)
        return grouped

    async def get(self, action_id: uuid.UUID) -> ActionRecord | None:
        row = (
            await self._tx.session.execute(self._select().where(MitigatingAction.id == action_id))
        ).first()
        if row is None:
            return None
        relevant = await self._relevant([row.id])
        return self._record(row, relevant.get(row.id, []))

    async def list_for_risk(
        self, risk_id: uuid.UUID, limit: int, after: tuple[date, datetime, uuid.UUID] | None
    ) -> list[ActionRecord]:
        """F7-05: alle risikoens handlinger, sorteret på deadline, oprettelse og id."""
        a = MitigatingAction
        stmt = self._select().where(a.risk_id == risk_id)
        order = (a.deadline, a.created_at, a.id)
        if after is not None:
            stmt = stmt.where(
                tuple_(*order) > tuple_(literal(after[0]), literal(after[1]), literal(after[2]))
            )
        rows = (await self._tx.session.execute(stmt.order_by(*order).limit(limit + 1))).all()
        relevant = await self._relevant([r.id for r in rows])
        return [self._record(r, relevant.get(r.id, [])) for r in rows]

    async def create(self, action: NewAction, actor_user_id: uuid.UUID) -> uuid.UUID:
        stmt = (
            insert(MitigatingAction)
            .values(
                tenant_id=self._tenant_id,
                risk_id=action.risk_id,
                scope=action.scope,
                unit_id=action.unit_id,
                description=action.description,
                responsible_user_id=action.responsible_user_id,
                deadline=action.deadline,
                status=action.status,
                expected_effect=action.expected_effect,
                completed_at=action.completed_at,
                created_by=actor_user_id,
                updated_by=actor_user_id,
            )
            .returning(MitigatingAction.id)
        )
        return (await self._tx.session.execute(stmt)).scalar_one()

    async def update_if_version(
        self, action_id: uuid.UUID, expected_version: int, values: Mapping[str, Any]
    ) -> CasResult:
        forbidden = set(values) - _UPDATABLE
        if forbidden:
            raise ValueError(f"Kolonner kan ikke opdateres: {sorted(forbidden)}")
        return await self._base.update_if_version(action_id, expected_version, values)

    async def replace_relevant_units(
        self, action_id: uuid.UUID, unit_ids: Sequence[uuid.UUID], actor_user_id: uuid.UUID
    ) -> None:
        """ACT-003: fælles handlings relevante enheder (`validate_action_unit_link`)."""
        wanted = list(dict.fromkeys(unit_ids))
        await self._tx.session.execute(
            delete(ActionUnitLink).where(
                ActionUnitLink.tenant_id == self._tenant_id,
                ActionUnitLink.action_id == action_id,
                ActionUnitLink.unit_id.not_in(wanted) if wanted else literal(True),
            )
        )
        existing = set(
            await self._tx.session.scalars(
                select(ActionUnitLink.unit_id).where(
                    ActionUnitLink.tenant_id == self._tenant_id,
                    ActionUnitLink.action_id == action_id,
                )
            )
        )
        new = [u for u in wanted if u not in existing]
        if new:
            await self._tx.session.execute(
                insert(ActionUnitLink).values(
                    [
                        {
                            "tenant_id": self._tenant_id,
                            "action_id": action_id,
                            "unit_id": unit_id,
                            "linked_by": actor_user_id,
                        }
                        for unit_id in new
                    ]
                )
            )

    async def active_member_of_any(self, unit_ids: Sequence[uuid.UUID], user_id: uuid.UUID) -> bool:
        """F7-05: aktiv bruger med aktivt medlemskab af mindst én af enhederne."""
        if not unit_ids:
            return False
        stmt = (
            select(UnitMembership.user_id)
            .join(
                User,
                (User.tenant_id == UnitMembership.tenant_id) & (User.id == UnitMembership.user_id),
            )
            .where(
                UnitMembership.tenant_id == self._tenant_id,
                UnitMembership.unit_id.in_(list(unit_ids)),
                UnitMembership.user_id == user_id,
                UnitMembership.is_active.is_(True),
                User.status == UserStatus.ACTIVE,
            )
            .limit(1)
        )
        return (await self._tx.session.scalar(stmt)) is not None
