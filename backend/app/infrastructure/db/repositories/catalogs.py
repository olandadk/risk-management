"""Risk Objectives og risikokategorier (02 `risk_objectives`, `risk_categories`).

Et element er fælles (`unit_id IS NULL`) eller lokalt for én enhed. Elementer slettes aldrig
(02 prevent_catalog_delete); de deaktiveres. `version` = `row_version` (ADR-0001).
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Select, case, func, literal, select, tuple_

from app.infrastructure.db.enums import UnitType
from app.infrastructure.db.models import OrganizationalUnit, RiskCategory, RiskObjective
from app.infrastructure.db.repository import CasResult, TenantRepository
from app.infrastructure.db.tenant_session import TenantSession

CatalogModel = type[RiskObjective] | type[RiskCategory]

_UPDATABLE = frozenset({"name", "description", "is_active", "parent_category_id", "updated_by"})


@dataclass(frozen=True, slots=True)
class CatalogItemRecord:
    id: uuid.UUID
    unit_id: uuid.UUID | None
    unit_type: UnitType | None
    name: str
    normalized_name: str
    description: str | None
    is_active: bool
    version: int
    parent_category_id: uuid.UUID | None = None
    code: str | None = None

    @property
    def scope_rank(self) -> int:
        """F5-06: fælles elementer før lokale."""
        return 0 if self.unit_id is None else 1


@dataclass(frozen=True, slots=True)
class NewCatalogItem:
    name: str
    description: str | None
    unit_id: uuid.UUID | None
    parent_category_id: uuid.UUID | None = None
    code: str | None = None


class CatalogRepository:
    """Fælles repository for begge katalogtyper; kategori-specifikke felter er valgfrie."""

    def __init__(self, tx: TenantSession, model: CatalogModel) -> None:
        self._tx = tx
        self._model = model
        self._base: TenantRepository[Any] = TenantRepository(tx, model)

    @property
    def _tenant_id(self) -> uuid.UUID:
        return self._tx.scope.tenant_id

    @property
    def _is_category(self) -> bool:
        return self._model is RiskCategory

    def _select(self) -> Select[Any]:
        m = self._model
        u = OrganizationalUnit
        columns: list[Any] = [
            m.id,
            m.unit_id,
            u.unit_type,
            m.name,
            m.normalized_name,
            m.description,
            m.is_active,
            m.row_version,
        ]
        if self._is_category:
            columns += [RiskCategory.parent_category_id, RiskCategory.code]
        return (
            select(*columns)
            .outerjoin(u, (u.tenant_id == m.tenant_id) & (u.id == m.unit_id))
            .where(m.tenant_id == self._tenant_id)
        )

    def _record(self, row: Any) -> CatalogItemRecord:
        return CatalogItemRecord(
            id=row.id,
            unit_id=row.unit_id,
            unit_type=UnitType(row.unit_type) if row.unit_type is not None else None,
            name=row.name,
            normalized_name=row.normalized_name,
            description=row.description,
            is_active=row.is_active,
            version=int(row.row_version),
            parent_category_id=row.parent_category_id if self._is_category else None,
            code=row.code if self._is_category else None,
        )

    async def list_page(
        self,
        unit_id: uuid.UUID | None,
        limit: int,
        after: tuple[int, str, uuid.UUID] | None,
    ) -> list[CatalogItemRecord]:
        """Fælles elementer (+ enhedens lokale, hvis `unit_id`), aktive og inaktive (F5-06).

        Keyset-sortering: (scope-rang, normaliseret navn, id).
        """
        m = self._model
        rank = case((m.unit_id.is_(None), 0), else_=1)
        stmt = self._select()
        stmt = (
            stmt.where(m.unit_id.is_(None) | (m.unit_id == unit_id))
            if unit_id
            else stmt.where(m.unit_id.is_(None))
        )
        if after is not None:
            stmt = stmt.where(
                tuple_(rank, m.normalized_name, m.id)
                > tuple_(literal(after[0]), literal(after[1]), literal(after[2]))
            )
        stmt = stmt.order_by(rank, m.normalized_name, m.id).limit(limit + 1)
        rows = (await self._tx.session.execute(stmt)).all()
        return [self._record(r) for r in rows]

    async def get(self, item_id: uuid.UUID) -> CatalogItemRecord | None:
        stmt = self._select().where(self._model.id == item_id)
        row = (await self._tx.session.execute(stmt)).first()
        return None if row is None else self._record(row)

    async def name_taken(
        self, unit_id: uuid.UUID | None, name: str, *, exclude_id: uuid.UUID | None = None
    ) -> bool:
        """Samme normalisering som 02 (`lower(btrim(name))`) inden for samme scope."""
        m = self._model
        stmt = select(m.id).where(
            m.tenant_id == self._tenant_id,
            m.normalized_name == func.lower(func.btrim(name)),
            m.unit_id.is_(None) if unit_id is None else m.unit_id == unit_id,
        )
        if exclude_id is not None:
            stmt = stmt.where(m.id != exclude_id)
        return (await self._tx.session.scalar(stmt.limit(1))) is not None

    async def tenant_codes(self) -> set[str]:
        """Skabelonkoder, der allerede findes som fælles kategorier (F5-01, idempotens)."""
        if not self._is_category:
            return set()
        rows = await self._tx.session.scalars(
            select(RiskCategory.code).where(
                RiskCategory.tenant_id == self._tenant_id,
                RiskCategory.unit_id.is_(None),
                RiskCategory.code.is_not(None),
            )
        )
        return {code for code in rows if code is not None}

    async def create(self, item: NewCatalogItem, actor_user_id: uuid.UUID) -> uuid.UUID:
        values: dict[str, Any] = {
            "tenant_id": self._tenant_id,
            "unit_id": item.unit_id,
            "name": item.name,
            "description": item.description,
            "created_by": actor_user_id,
            "updated_by": actor_user_id,
        }
        if self._is_category:
            values["parent_category_id"] = item.parent_category_id
            values["code"] = item.code
        entity = self._model(**values)
        await self._base.add(entity)
        return entity.id

    async def update_if_version(
        self, item_id: uuid.UUID, expected_version: int, values: Mapping[str, Any]
    ) -> CasResult:
        allowed = _UPDATABLE if self._is_category else _UPDATABLE - {"parent_category_id"}
        forbidden = set(values) - allowed
        if forbidden:
            raise ValueError(f"Kolonner kan ikke opdateres: {sorted(forbidden)}")
        return await self._base.update_if_version(item_id, expected_version, values)
