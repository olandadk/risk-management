"""Tenant-afgrænset repository-basis og atomisk compare-and-swap (ADR-0001).

Alle forespørgsler filtreres eksplicit på `tenant_id` fra det validerede `TenantScope`
(applikationslag). RLS håndhæver det samme i databasen (defense-in-depth, 01 §26).
"""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from sqlalchemy import ColumnElement, Select, inspect, select, update

from app.infrastructure.db.base import Base
from app.infrastructure.db.tenant_session import TenantSession

# Kolonner, som en CAS-opdatering aldrig må sætte direkte.
_PROTECTED_COLUMNS = frozenset({"tenant_id", "id", "row_version"})


class CasOutcome(StrEnum):
    UPDATED = "updated"
    NOT_FOUND = "not_found"
    VERSION_MISMATCH = "version_mismatch"


@dataclass(frozen=True, slots=True)
class CasResult:
    outcome: CasOutcome
    new_version: int | None = None


class TenantRepository[M: Base]:
    """Basis for repositories over tabeller med `tenant_id` og en `id`-kolonne."""

    def __init__(self, tx: TenantSession, model: type[M]) -> None:
        mapper = inspect(model)
        columns = mapper.columns
        if "tenant_id" not in columns or "id" not in columns:
            raise TypeError(f"{model.__name__} er ikke en tenant-entitet med id")
        self._tx = tx
        self._model = model
        self._tenant_col: ColumnElement[uuid.UUID] = columns["tenant_id"]
        self._id_col: ColumnElement[Any] = columns["id"]
        self._version_col: ColumnElement[int] | None = columns.get("row_version")

    @property
    def tenant_id(self) -> uuid.UUID:
        return self._tx.scope.tenant_id

    def visibility_criteria(self) -> Sequence[ColumnElement[bool]]:
        """Ekstra kriterier for »findes« (fx soft delete). Overstyres pr. entitet."""
        return ()

    def _where(self, object_id: Any) -> list[ColumnElement[bool]]:
        return [
            self._tenant_col == self.tenant_id,
            self._id_col == object_id,
            *self.visibility_criteria(),
        ]

    def scoped_select(self) -> Select[tuple[M]]:
        return select(self._model).where(self._tenant_col == self.tenant_id)

    async def get(self, object_id: Any) -> M | None:
        stmt = select(self._model).where(*self._where(object_id))
        result = await self._tx.session.execute(stmt)
        return result.scalar_one_or_none()

    async def add(self, entity: M) -> M:
        """Persistér en ny række i scope-tenanten. Fremmed `tenant_id` afvises."""
        current = inspect(entity).attrs.tenant_id.value
        if current is None:
            entity.tenant_id = self.tenant_id  # type: ignore[attr-defined]
        elif current != self.tenant_id:
            raise ValueError("entity.tenant_id matcher ikke repository-scope")
        self._tx.session.add(entity)
        await self._tx.session.flush()
        return entity

    async def update_if_version(
        self, object_id: Any, expected_version: int, values: Mapping[str, Any]
    ) -> CasResult:
        """Atomisk CAS: `UPDATE … WHERE tenant_id AND id AND row_version = :expected`.

        0 påvirkede rækker skelnes med et tenant-scopet opslag i samme transaktion:
        rækken findes ikke (eller er fremmed/usynlig) → NOT_FOUND, ellers VERSION_MISMATCH.
        """
        if self._version_col is None:
            raise TypeError(f"{self._model.__name__} har ingen row_version")
        if expected_version < 1:
            raise ValueError("expected_version skal være ≥ 1")
        forbidden = _PROTECTED_COLUMNS.intersection(values)
        if forbidden:
            raise ValueError(f"Kolonner kan ikke opdateres via CAS: {sorted(forbidden)}")
        if not values:
            raise ValueError("Ingen værdier at opdatere")

        stmt = (
            update(self._model)
            .where(*self._where(object_id), self._version_col == expected_version)
            .values(**values)
            .returning(self._version_col)
            .execution_options(synchronize_session=False)
        )
        new_version = (await self._tx.session.execute(stmt)).scalar_one_or_none()
        if new_version is not None:
            return CasResult(CasOutcome.UPDATED, int(new_version))

        exists = await self._tx.session.scalar(
            select(self._version_col).where(*self._where(object_id))
        )
        if exists is None:
            return CasResult(CasOutcome.NOT_FOUND)
        return CasResult(CasOutcome.VERSION_MISMATCH)
