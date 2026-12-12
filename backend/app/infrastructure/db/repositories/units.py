"""Programmer og projekter: én fælles tabel `organizational_units` (CP-01; 03 »Binding decisions«).

`/programs` og `/projects` er logiske API-ressourcer over samme tabel. `version` =
`row_version` (ADR-0001). `code` er uforanderlig og indgår aldrig i en opdatering.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import Select, exists, select
from sqlalchemy.orm import aliased

from app.infrastructure.db.enums import UnitRole, UnitType
from app.infrastructure.db.models import OrganizationalUnit, UnitMembership
from app.infrastructure.db.repository import CasResult, TenantRepository
from app.infrastructure.db.tenant_session import TenantSession

_Parent = aliased(OrganizationalUnit, name="parent_program")

_UPDATABLE = frozenset({"name", "description", "is_active", "parent_program_id", "updated_by"})


@dataclass(frozen=True, slots=True)
class UnitRefRecord:
    id: uuid.UUID
    unit_type: UnitType
    code: str
    name: str


@dataclass(frozen=True, slots=True)
class UnitRecord:
    id: uuid.UUID
    unit_type: UnitType
    code: str
    name: str
    description: str | None
    is_active: bool
    created_at: datetime
    version: int
    primary_admin_user_id: uuid.UUID
    program: UnitRefRecord | None


class UnitRepository:
    def __init__(self, tx: TenantSession) -> None:
        self._tx = tx
        self._base = TenantRepository(tx, OrganizationalUnit)

    @property
    def _tenant_id(self) -> uuid.UUID:
        return self._tx.scope.tenant_id

    def _select(self) -> Select[Any]:
        u = OrganizationalUnit
        return (
            select(
                u.id,
                u.unit_type,
                u.code,
                u.name,
                u.description,
                u.is_active,
                u.created_at,
                u.row_version,
                u.primary_admin_user_id,
                _Parent.id.label("p_id"),
                _Parent.unit_type.label("p_type"),
                _Parent.code.label("p_code"),
                _Parent.name.label("p_name"),
            )
            .outerjoin(
                _Parent,
                (_Parent.tenant_id == u.tenant_id) & (_Parent.id == u.parent_program_id),
            )
            .where(u.tenant_id == self._tenant_id)
        )

    @staticmethod
    def _record(row: Any) -> UnitRecord:
        program = (
            UnitRefRecord(row.p_id, UnitType(row.p_type), row.p_code, row.p_name)
            if row.p_id is not None
            else None
        )
        return UnitRecord(
            id=row.id,
            unit_type=UnitType(row.unit_type),
            code=row.code,
            name=row.name,
            description=row.description,
            is_active=row.is_active,
            created_at=row.created_at,
            version=int(row.row_version),
            primary_admin_user_id=row.primary_admin_user_id,
            program=program,
        )

    async def list_page(
        self,
        unit_type: UnitType,
        limit: int,
        after_code: str | None,
        visible_to_user: uuid.UUID | None,
    ) -> list[UnitRecord]:
        """Keyset-side sorteret på `code` (entydig i tenanten). `visible_to_user` begrænser til
        aktive enheder med aktivt medlemskab (F4-05); `None` = alle (tenantadmin)."""
        u = OrganizationalUnit
        stmt = self._select().where(u.unit_type == unit_type)
        if visible_to_user is not None:
            stmt = stmt.where(
                u.is_active.is_(True),
                exists().where(
                    UnitMembership.tenant_id == u.tenant_id,
                    UnitMembership.unit_id == u.id,
                    UnitMembership.user_id == visible_to_user,
                    UnitMembership.is_active.is_(True),
                ),
            )
        if after_code is not None:
            stmt = stmt.where(u.code > after_code)
        rows = (await self._tx.session.execute(stmt.order_by(u.code).limit(limit + 1))).all()
        return [self._record(r) for r in rows]

    async def get(self, unit_id: uuid.UUID) -> UnitRecord | None:
        stmt = self._select().where(OrganizationalUnit.id == unit_id)
        row = (await self._tx.session.execute(stmt)).first()
        return None if row is None else self._record(row)

    async def code_exists(self, code: str) -> bool:
        found = await self._tx.session.scalar(
            select(OrganizationalUnit.id).where(
                OrganizationalUnit.tenant_id == self._tenant_id, OrganizationalUnit.code == code
            )
        )
        return found is not None

    async def create(
        self,
        *,
        unit_type: UnitType,
        code: str,
        name: str,
        description: str | None,
        parent_program_id: uuid.UUID | None,
        primary_admin_user_id: uuid.UUID,
        actor_user_id: uuid.UUID,
    ) -> uuid.UUID:
        """Opret enheden og den primære administrators UNIT_ADMIN-medlemskab i samme transaktion
        (02 trg_units_primary_admin er DEFERRABLE INITIALLY DEFERRED og kontrolleres ved COMMIT)."""
        unit = OrganizationalUnit(
            tenant_id=self._tenant_id,
            unit_type=unit_type,
            code=code,
            name=name,
            description=description,
            parent_program_id=parent_program_id,
            primary_admin_user_id=primary_admin_user_id,
            created_by=actor_user_id,
            updated_by=actor_user_id,
        )
        await self._base.add(unit)
        self._tx.session.add(
            UnitMembership(
                tenant_id=self._tenant_id,
                unit_id=unit.id,
                user_id=primary_admin_user_id,
                role=UnitRole.UNIT_ADMIN,
                granted_by=actor_user_id,
            )
        )
        await self._tx.session.flush()
        return unit.id

    async def update_if_version(
        self, unit_id: uuid.UUID, expected_version: int, values: Mapping[str, Any]
    ) -> CasResult:
        forbidden = set(values) - _UPDATABLE
        if forbidden:
            # `code` er uforanderlig (Kontraktbeslutning 2026-12-03; 04 ProgramUpdate).
            raise ValueError(f"Kolonner kan ikke opdateres: {sorted(forbidden)}")
        return await self._base.update_if_version(unit_id, expected_version, values)
