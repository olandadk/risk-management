"""Enhedsmedlemskaber (`unit_memberships`; 04 UnitMember; F4-01/F4-02).

`UnitMember.id` = `users.id` (PK er `tenant_id, unit_id, user_id`); `version` = `row_version`.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Select, literal, select, tuple_, update

from app.infrastructure.db.enums import UnitRole, UserStatus
from app.infrastructure.db.models import UnitMembership, User
from app.infrastructure.db.repository import CasOutcome, CasResult
from app.infrastructure.db.tenant_session import TenantSession

_UPDATABLE = frozenset({"role", "is_active", "granted_by"})


@dataclass(frozen=True, slots=True)
class UnitMemberRecord:
    user_id: uuid.UUID
    display_name: str
    email: str | None
    user_status: UserStatus
    role: UnitRole
    is_active: bool
    version: int


class UnitMemberRepository:
    def __init__(self, tx: TenantSession) -> None:
        self._tx = tx

    @property
    def _tenant_id(self) -> uuid.UUID:
        return self._tx.scope.tenant_id

    def _select(self, unit_id: uuid.UUID) -> Select[Any]:
        m = UnitMembership
        return (
            select(
                m.user_id,
                m.role,
                m.is_active,
                m.row_version,
                User.display_name,
                User.email,
                User.status,
            )
            .join(User, (User.tenant_id == m.tenant_id) & (User.id == m.user_id))
            .where(m.tenant_id == self._tenant_id, m.unit_id == unit_id)
        )

    @staticmethod
    def _record(row: Any) -> UnitMemberRecord:
        return UnitMemberRecord(
            user_id=row.user_id,
            display_name=row.display_name,
            email=row.email,
            user_status=UserStatus(row.status),
            role=UnitRole(row.role),
            is_active=row.is_active,
            version=int(row.row_version),
        )

    async def list_page(
        self, unit_id: uuid.UUID, limit: int, after: tuple[str, uuid.UUID] | None
    ) -> list[UnitMemberRecord]:
        stmt = self._select(unit_id)
        if after is not None:
            stmt = stmt.where(
                tuple_(User.display_name, User.id) > tuple_(literal(after[0]), literal(after[1]))
            )
        stmt = stmt.order_by(User.display_name, User.id).limit(limit + 1)
        return [self._record(r) for r in (await self._tx.session.execute(stmt)).all()]

    async def get(self, unit_id: uuid.UUID, user_id: uuid.UUID) -> UnitMemberRecord | None:
        stmt = self._select(unit_id).where(UnitMembership.user_id == user_id)
        row = (await self._tx.session.execute(stmt)).first()
        return None if row is None else self._record(row)

    async def create(
        self, unit_id: uuid.UUID, user_id: uuid.UUID, role: UnitRole, granted_by: uuid.UUID
    ) -> None:
        self._tx.session.add(
            UnitMembership(
                tenant_id=self._tenant_id,
                unit_id=unit_id,
                user_id=user_id,
                role=role,
                granted_by=granted_by,
            )
        )
        await self._tx.session.flush()

    async def update_if_version(
        self,
        unit_id: uuid.UUID,
        user_id: uuid.UUID,
        expected_version: int,
        values: Mapping[str, Any],
    ) -> CasResult:
        """Atomisk CAS på den sammensatte nøgle (ADR-0001 pkt. 4–5)."""
        if not values or set(values) - _UPDATABLE:
            raise ValueError("Kun role/is_active/granted_by kan sættes")
        m = UnitMembership
        key = (m.tenant_id == self._tenant_id, m.unit_id == unit_id, m.user_id == user_id)
        new_version = await self._tx.session.scalar(
            update(m)
            .where(*key, m.row_version == expected_version)
            .values(**values)
            .returning(m.row_version)
            .execution_options(synchronize_session=False)
        )
        if new_version is not None:
            return CasResult(CasOutcome.UPDATED, int(new_version))
        current = await self._tx.session.scalar(select(m.row_version).where(*key))
        return CasResult(CasOutcome.NOT_FOUND if current is None else CasOutcome.VERSION_MISMATCH)
