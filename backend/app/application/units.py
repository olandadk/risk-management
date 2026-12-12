"""Programmer og projekter (06 §6 Fase 4; ORG-010–ORG-013; CP-01).

`listPrograms`, `createProgram`, `getProgram`, `updateProgram` og de tilsvarende projekt-
operationer er logiske visninger over `organizational_units`. Kun TENANT_ADMIN opretter og
vedligeholder (ORG-012); læseadgang følger CR-2026-12-12-fase4-organization pkt. 3 (F4-05).
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.application.audit import (
    ACTION_UNIT_CREATED,
    ACTION_UNIT_MEMBERSHIP_CREATED,
    ACTION_UNIT_UPDATED,
    OBJECT_UNIT,
    OBJECT_UNIT_MEMBERSHIP,
    correlation_reference,
)
from app.application.idempotency import (
    IdempotentRequest,
    JsonBody,
    MutationResponse,
    run_idempotent,
)
from app.application.pagination import Page, decode_code_cursor, make_page
from app.application.tenant_context import TenantContextFactory
from app.domain.errors import (
    NotFoundError,
    PreconditionFailedError,
    RequestValidationFailedError,
)
from app.domain.identity import EntraIdentity
from app.domain.organization import UnitCodeTakenError, require_non_blank
from app.domain.policy import Permission, Principal, UnitRoleName, can_see_unit, require
from app.infrastructure.db.enums import UnitType
from app.infrastructure.db.repositories.audit import append_audit_event
from app.infrastructure.db.repositories.members import TenantMemberRepository
from app.infrastructure.db.repositories.units import UnitRecord, UnitRepository
from app.infrastructure.db.repository import CasOutcome
from app.infrastructure.db.tenant_session import TenantSession

# Sentinel: feltet var ikke med i PATCH-body (adskilt fra eksplicit null).
UNSET: Any = object()


@dataclass(frozen=True, slots=True)
class NewUnit:
    code: str
    name: str
    description: str | None
    administrator_user_id: uuid.UUID
    program_id: uuid.UUID | None = None


@dataclass(frozen=True, slots=True)
class UnitChanges:
    name: str = UNSET
    description: str | None = UNSET
    is_active: bool = UNSET
    program_id: uuid.UUID | None = UNSET


def _snapshot(record: UnitRecord) -> dict[str, Any]:
    return {
        "code": record.code,
        "name": record.name,
        "description": record.description,
        "isActive": record.is_active,
        "programId": str(record.program.id) if record.program else None,
    }


async def _audit(
    tx: TenantSession,
    principal: Principal,
    *,
    action: str,
    object_type: str,
    object_id: uuid.UUID | None,
    unit_id: uuid.UUID,
    before: dict[str, Any] | None,
    after: dict[str, Any],
) -> None:
    correlation_id, request_id = correlation_reference()
    await append_audit_event(
        tx,
        actor_user_id=principal.user_id,
        action_type=action,
        object_type=object_type,
        object_id=object_id,
        before=before,
        after=after,
        correlation_id=correlation_id,
        request_id=request_id,
        unit_id=unit_id,
    )


async def load_visible_unit(
    tx: TenantSession, principal: Principal, unit_type: UnitType, unit_id: uuid.UUID
) -> UnitRecord:
    """Enheden findes, har den forventede type og er synlig for kalderen – ellers 404."""
    record = await UnitRepository(tx).get(unit_id)
    if (
        record is None
        or record.unit_type != unit_type
        or not can_see_unit(principal, record.id, unit_is_active=record.is_active)
    ):
        raise NotFoundError()
    return record


async def _require_program(repo: UnitRepository, program_id: uuid.UUID) -> None:
    """Projektets programrelation skal pege på et program i samme tenant (ORG-011, 02 trigger)."""
    program = await repo.get(program_id)
    if program is None or program.unit_type != UnitType.PROGRAM:
        raise RequestValidationFailedError("body.programId", "programId must reference a program")


class UnitService:
    def __init__(self, contexts: TenantContextFactory) -> None:
        self._contexts = contexts

    async def list_units(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        unit_type: UnitType,
        limit: int,
        cursor: str | None,
    ) -> Page[UnitRecord]:
        after = decode_code_cursor(cursor)
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            visible_to = None if principal.is_tenant_admin else principal.user_id
            rows = await UnitRepository(tx).list_page(unit_type, limit, after, visible_to)
            return make_page(rows, limit, lambda r: (r.code,))

    async def get_unit(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        unit_type: UnitType,
        unit_id: uuid.UUID,
    ) -> UnitRecord:
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            return await load_visible_unit(tx, principal, unit_type, unit_id)

    async def create_unit(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        unit_type: UnitType,
        request: IdempotentRequest,
        data: NewUnit,
        to_body: Callable[[UnitRecord], JsonBody],
    ) -> MutationResponse:
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            require(principal, Permission.UNITS_MANAGE)
            name = require_non_blank(data.name, "body.name")

            async def mutate() -> tuple[int, JsonBody]:
                repo = UnitRepository(tx)
                if not await TenantMemberRepository(tx).is_active_user(data.administrator_user_id):
                    raise RequestValidationFailedError(
                        "body.administratorUserId", "administratorUserId must be an active user"
                    )
                if data.program_id is not None:
                    await _require_program(repo, data.program_id)
                if await repo.code_exists(data.code):
                    raise UnitCodeTakenError()
                unit_id = await repo.create(
                    unit_type=unit_type,
                    code=data.code,
                    name=name,
                    description=data.description,
                    parent_program_id=data.program_id,
                    primary_admin_user_id=data.administrator_user_id,
                    actor_user_id=principal.user_id,
                )
                record = await repo.get(unit_id)
                if record is None:  # pragma: no cover
                    raise NotFoundError()
                await _audit(
                    tx,
                    principal,
                    action=ACTION_UNIT_CREATED,
                    object_type=OBJECT_UNIT,
                    object_id=unit_id,
                    unit_id=unit_id,
                    before=None,
                    after=_snapshot(record),
                )
                await _audit(
                    tx,
                    principal,
                    action=ACTION_UNIT_MEMBERSHIP_CREATED,
                    object_type=OBJECT_UNIT_MEMBERSHIP,
                    object_id=data.administrator_user_id,
                    unit_id=unit_id,
                    before=None,
                    after={"role": UnitRoleName.UNIT_ADMIN.value, "isActive": True},
                )
                return 201, to_body(record)

            return await run_idempotent(tx, request, principal.user_id, mutate)

    async def update_unit(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        unit_type: UnitType,
        unit_id: uuid.UUID,
        expected_version: int,
        changes: UnitChanges,
    ) -> UnitRecord:
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            before = await load_visible_unit(tx, principal, unit_type, unit_id)
            require(principal, Permission.UNITS_MANAGE)
            repo = UnitRepository(tx)
            values: dict[str, Any] = {"updated_by": principal.user_id}
            if changes.name is not UNSET:
                values["name"] = require_non_blank(changes.name, "body.name")
            if changes.description is not UNSET:
                values["description"] = changes.description
            if changes.is_active is not UNSET:
                values["is_active"] = changes.is_active
            if changes.program_id is not UNSET:
                if unit_type != UnitType.PROJECT:  # pragma: no cover – kun ProjectUpdate
                    raise RequestValidationFailedError("body.programId", "Only projects")
                if changes.program_id is not None:
                    await _require_program(repo, changes.program_id)
                values["parent_program_id"] = changes.program_id
            if before.version != expected_version:
                raise PreconditionFailedError()

            result = await repo.update_if_version(unit_id, expected_version, values)
            if result.outcome is CasOutcome.NOT_FOUND:
                raise NotFoundError()
            if result.outcome is CasOutcome.VERSION_MISMATCH:
                raise PreconditionFailedError()
            after = await repo.get(unit_id)
            if after is None:  # pragma: no cover
                raise NotFoundError()
            await _audit(
                tx,
                principal,
                action=ACTION_UNIT_UPDATED,
                object_type=OBJECT_UNIT,
                object_id=unit_id,
                unit_id=unit_id,
                before=_snapshot(before),
                after=_snapshot(after),
            )
            return after
