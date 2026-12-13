"""Risk Objectives og risikokategorier (06 §6 Fase 5; OBJ-002–OBJ-008, CAT-001–CAT-006).

Fælles elementer administreres af virksomhedsadministrator; lokale elementer af
virksomhedsadministrator eller enhedens UNIT_ADMIN (05 §3.3; F5-04). Elementer slettes aldrig,
men deaktiveres (OBJ-006, CAT-006). Alle ændringer auditlogges i samme transaktion (OBJ-008).
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from app.application.audit import (
    ACTION_RISK_CATEGORY_CREATED,
    ACTION_RISK_CATEGORY_UPDATED,
    ACTION_RISK_OBJECTIVE_CREATED,
    ACTION_RISK_OBJECTIVE_UPDATED,
    OBJECT_RISK_CATEGORY,
    OBJECT_RISK_OBJECTIVE,
    correlation_reference,
)
from app.application.idempotency import (
    IdempotentRequest,
    JsonBody,
    MutationResponse,
    run_idempotent,
)
from app.application.pagination import Page, decode_cursor, make_page
from app.application.tenant_context import TenantContextFactory
from app.application.tenant_defaults import ensure_tenant_defaults
from app.application.units import UNSET, load_visible_unit

__all__ = ["UNSET", "CatalogKind", "CatalogService", "ItemChanges", "NewItem", "scope_of"]
from app.domain.catalogs import CatalogNameTakenError, CatalogScope
from app.domain.errors import (
    NotFoundError,
    PreconditionFailedError,
    RequestValidationFailedError,
)
from app.domain.identity import EntraIdentity
from app.domain.organization import require_non_blank
from app.domain.policy import (
    Permission,
    Principal,
    can_see_unit,
    require,
    require_unit_configuration_manage,
)
from app.infrastructure.db.enums import UnitType
from app.infrastructure.db.models import RiskCategory, RiskObjective
from app.infrastructure.db.repositories.audit import append_audit_event
from app.infrastructure.db.repositories.catalogs import (
    CatalogItemRecord,
    CatalogRepository,
    NewCatalogItem,
)
from app.infrastructure.db.repositories.units import UnitRepository
from app.infrastructure.db.repository import CasOutcome
from app.infrastructure.db.tenant_session import TenantSession

PARENT_PATH = "body.parentTenantCategoryId"


class CatalogKind(StrEnum):
    OBJECTIVE = "objective"
    CATEGORY = "category"


_MODEL: dict[CatalogKind, type[RiskObjective] | type[RiskCategory]] = {
    CatalogKind.OBJECTIVE: RiskObjective,
    CatalogKind.CATEGORY: RiskCategory,
}
_ACTIONS = {
    CatalogKind.OBJECTIVE: (
        ACTION_RISK_OBJECTIVE_CREATED,
        ACTION_RISK_OBJECTIVE_UPDATED,
        OBJECT_RISK_OBJECTIVE,
    ),
    CatalogKind.CATEGORY: (
        ACTION_RISK_CATEGORY_CREATED,
        ACTION_RISK_CATEGORY_UPDATED,
        OBJECT_RISK_CATEGORY,
    ),
}


@dataclass(frozen=True, slots=True)
class NewItem:
    name: str
    description: str | None
    parent_tenant_category_id: uuid.UUID | None = None


@dataclass(frozen=True, slots=True)
class ItemChanges:
    name: str = UNSET
    description: str | None = UNSET
    is_active: bool = UNSET
    parent_tenant_category_id: uuid.UUID | None = UNSET


def scope_of(record: CatalogItemRecord) -> CatalogScope:
    if record.unit_type is None:
        return CatalogScope.TENANT
    return CatalogScope.PROGRAM if record.unit_type == UnitType.PROGRAM else CatalogScope.PROJECT


def catalog_snapshot(record: CatalogItemRecord, kind: CatalogKind) -> dict[str, Any]:
    snapshot: dict[str, Any] = {
        "name": record.name,
        "description": record.description,
        "isActive": record.is_active,
        "scopeType": scope_of(record).value,
        "scopeId": str(record.unit_id) if record.unit_id else None,
    }
    if kind is CatalogKind.CATEGORY:
        parent = record.parent_category_id
        snapshot["parentTenantCategoryId"] = str(parent) if parent else None
    return snapshot


def _decode_catalog_cursor(cursor: str | None) -> tuple[int, str, uuid.UUID] | None:
    values = decode_cursor(cursor, 3)
    if values is None:
        return None
    try:
        rank = int(values[0])
        if rank not in (0, 1):
            raise ValueError
        return rank, values[1], uuid.UUID(values[2])
    except ValueError:
        raise RequestValidationFailedError("query.cursor", "Invalid cursor") from None


async def _require_parent(
    repo: CatalogRepository,
    parent_id: uuid.UUID,
    *,
    item_unit_id: uuid.UUID | None,
    must_be_active: bool,
) -> None:
    """F5-07: kun lokale kategorier har forælder; forælderen er en (aktiv) tenantkategori."""
    if item_unit_id is None:
        raise RequestValidationFailedError(
            PARENT_PATH, "Only local categories can have a parent tenant category"
        )
    parent = await repo.get(parent_id)
    if parent is None or parent.unit_id is not None or (must_be_active and not parent.is_active):
        raise RequestValidationFailedError(
            PARENT_PATH, "parentTenantCategoryId must reference an active tenant category"
        )


class CatalogService:
    def __init__(self, contexts: TenantContextFactory, kind: CatalogKind) -> None:
        self._contexts = contexts
        self._kind = kind

    def _repo(self, tx: TenantSession) -> CatalogRepository:
        return CatalogRepository(tx, _MODEL[self._kind])

    async def _audit(
        self,
        tx: TenantSession,
        principal: Principal,
        *,
        created: bool,
        record: CatalogItemRecord,
        before: dict[str, Any] | None,
    ) -> None:
        created_action, updated_action, object_type = _ACTIONS[self._kind]
        correlation_id, request_id = correlation_reference()
        await append_audit_event(
            tx,
            actor_user_id=principal.user_id,
            action_type=created_action if created else updated_action,
            object_type=object_type,
            object_id=record.id,
            before=before,
            after=catalog_snapshot(record, self._kind),
            correlation_id=correlation_id,
            request_id=request_id,
            unit_id=record.unit_id,
        )

    # ------------------------------------------------------------------ lister

    async def list_tenant(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        tenant_id: uuid.UUID,
        limit: int,
        cursor: str | None,
    ) -> Page[CatalogItemRecord]:
        after = _decode_catalog_cursor(cursor)
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            if tenant_id != principal.scope.tenant_id:
                raise NotFoundError()
            require(principal, Permission.TENANT_CATALOGS_READ)
            await ensure_tenant_defaults(tx, principal)
            rows = await self._repo(tx).list_page(None, limit, after)
            return make_page(rows, limit, lambda r: (r.scope_rank, r.normalized_name, r.id))

    async def list_unit(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        unit_type: UnitType,
        unit_id: uuid.UUID,
        limit: int,
        cursor: str | None,
    ) -> Page[CatalogItemRecord]:
        after = _decode_catalog_cursor(cursor)
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            await load_visible_unit(tx, principal, unit_type, unit_id)
            await ensure_tenant_defaults(tx, principal)
            rows = await self._repo(tx).list_page(unit_id, limit, after)
            return make_page(rows, limit, lambda r: (r.scope_rank, r.normalized_name, r.id))

    # ------------------------------------------------------------------ opret

    async def _create(
        self,
        tx: TenantSession,
        principal: Principal,
        request: IdempotentRequest,
        data: NewItem,
        unit_id: uuid.UUID | None,
        to_body: Callable[[CatalogItemRecord], JsonBody],
    ) -> MutationResponse:
        name = require_non_blank(data.name, "body.name")

        async def mutate() -> tuple[int, JsonBody]:
            repo = self._repo(tx)
            parent_id = data.parent_tenant_category_id
            if self._kind is CatalogKind.OBJECTIVE:
                parent_id = None
            elif parent_id is not None:
                await _require_parent(repo, parent_id, item_unit_id=unit_id, must_be_active=True)
            if await repo.name_taken(unit_id, name):
                raise CatalogNameTakenError()
            item_id = await repo.create(
                NewCatalogItem(
                    name=name,
                    description=data.description,
                    unit_id=unit_id,
                    parent_category_id=parent_id,
                ),
                principal.user_id,
            )
            record = await repo.get(item_id)
            if record is None:  # pragma: no cover
                raise NotFoundError()
            await self._audit(tx, principal, created=True, record=record, before=None)
            return 201, to_body(record)

        return await run_idempotent(tx, request, principal.user_id, mutate)

    async def create_tenant(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        tenant_id: uuid.UUID,
        request: IdempotentRequest,
        data: NewItem,
        to_body: Callable[[CatalogItemRecord], JsonBody],
    ) -> MutationResponse:
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            if tenant_id != principal.scope.tenant_id:
                raise NotFoundError()
            require(principal, Permission.TENANT_CATALOGS_MANAGE)
            await ensure_tenant_defaults(tx, principal)
            return await self._create(tx, principal, request, data, None, to_body)

    async def create_unit(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        unit_type: UnitType,
        unit_id: uuid.UUID,
        request: IdempotentRequest,
        data: NewItem,
        to_body: Callable[[CatalogItemRecord], JsonBody],
    ) -> MutationResponse:
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            await load_visible_unit(tx, principal, unit_type, unit_id)
            require_unit_configuration_manage(principal, unit_id)
            await ensure_tenant_defaults(tx, principal)
            return await self._create(tx, principal, request, data, unit_id, to_body)

    # ------------------------------------------------------------------ opdatér

    async def update(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        item_id: uuid.UUID,
        expected_version: int,
        changes: ItemChanges,
    ) -> CatalogItemRecord:
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            repo = self._repo(tx)
            before = await repo.get(item_id)
            if before is None:
                raise NotFoundError()
            if before.unit_id is None:
                require(principal, Permission.TENANT_CATALOGS_MANAGE)
            else:
                # F5-05: et lokalt element i en usynlig enhed findes ikke for kalderen.
                unit = await UnitRepository(tx).get(before.unit_id)
                if unit is None or not can_see_unit(
                    principal, unit.id, unit_is_active=unit.is_active
                ):
                    raise NotFoundError()
                require_unit_configuration_manage(principal, unit.id)

            values: dict[str, Any] = {"updated_by": principal.user_id}
            if changes.name is not UNSET:
                values["name"] = require_non_blank(changes.name, "body.name")
                if await repo.name_taken(before.unit_id, values["name"], exclude_id=item_id):
                    raise CatalogNameTakenError()
            if changes.description is not UNSET:
                values["description"] = changes.description
            if changes.is_active is not UNSET:
                values["is_active"] = changes.is_active
            if (
                self._kind is CatalogKind.CATEGORY
                and changes.parent_tenant_category_id is not UNSET
            ):
                parent_id = changes.parent_tenant_category_id
                if parent_id is not None and parent_id != before.parent_category_id:
                    await _require_parent(
                        repo, parent_id, item_unit_id=before.unit_id, must_be_active=True
                    )
                values["parent_category_id"] = parent_id
            if before.version != expected_version:
                raise PreconditionFailedError()

            result = await repo.update_if_version(item_id, expected_version, values)
            if result.outcome is CasOutcome.NOT_FOUND:
                raise NotFoundError()
            if result.outcome is CasOutcome.VERSION_MISMATCH:
                raise PreconditionFailedError()
            after = await repo.get(item_id)
            if after is None:  # pragma: no cover
                raise NotFoundError()
            await self._audit(
                tx,
                principal,
                created=False,
                record=after,
                before=catalog_snapshot(before, self._kind),
            )
            return after
