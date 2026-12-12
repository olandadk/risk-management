"""Enhedsmedlemskaber: listUnitMembers, createUnitMember, updateUnitMember (06 §6 Fase 4).

IAM-003/IAM-004: kun administratorer tildeler og fjerner adgang; ingen selvtilmelding.
IAM-005/IAM-006: en bruger kan være medlem af flere enheder med forskellige roller.
»Fjern adgang« = `isActive: false` (02 unit_memberships.is_active); ingen fysisk sletning.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.application.audit import (
    ACTION_UNIT_MEMBERSHIP_CREATED,
    ACTION_UNIT_MEMBERSHIP_UPDATED,
    OBJECT_UNIT_MEMBERSHIP,
    correlation_reference,
)
from app.application.idempotency import (
    IdempotentRequest,
    JsonBody,
    MutationResponse,
    run_idempotent,
)
from app.application.pagination import Page, decode_name_cursor, make_page
from app.application.tenant_context import TenantContextFactory
from app.application.units import load_visible_unit
from app.domain.errors import NotFoundError, PreconditionFailedError, RequestValidationFailedError
from app.domain.identity import EntraIdentity
from app.domain.organization import AlreadyMemberError, ensure_primary_admin_kept
from app.domain.policy import Principal, UnitRoleName, require_unit_members_manage
from app.infrastructure.db.enums import UnitRole, UnitType
from app.infrastructure.db.repositories.audit import append_audit_event
from app.infrastructure.db.repositories.members import TenantMemberRepository
from app.infrastructure.db.repositories.unit_members import UnitMemberRecord, UnitMemberRepository
from app.infrastructure.db.repository import CasOutcome
from app.infrastructure.db.tenant_session import TenantSession

_TO_DB = {UnitRoleName.UNIT_ADMIN: UnitRole.UNIT_ADMIN, UnitRoleName.USER: UnitRole.USER}
_TO_API = {db: api for api, db in _TO_DB.items()}


def api_unit_role(role: UnitRole) -> UnitRoleName:
    return _TO_API[role]


@dataclass(frozen=True, slots=True)
class UnitMemberChanges:
    role: UnitRoleName | None = None
    is_active: bool | None = None


def _snapshot(record: UnitMemberRecord) -> dict[str, Any]:
    return {"role": api_unit_role(record.role).value, "isActive": record.is_active}


async def _audit(
    tx: TenantSession,
    principal: Principal,
    action: str,
    unit_id: uuid.UUID,
    user_id: uuid.UUID,
    before: dict[str, Any] | None,
    after: dict[str, Any],
) -> None:
    correlation_id, request_id = correlation_reference()
    await append_audit_event(
        tx,
        actor_user_id=principal.user_id,
        action_type=action,
        object_type=OBJECT_UNIT_MEMBERSHIP,
        object_id=user_id,
        before=before,
        after=after,
        correlation_id=correlation_id,
        request_id=request_id,
        unit_id=unit_id,
    )


class UnitMemberService:
    def __init__(self, contexts: TenantContextFactory) -> None:
        self._contexts = contexts

    async def list_members(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        unit_type: UnitType,
        unit_id: uuid.UUID,
        limit: int,
        cursor: str | None,
    ) -> Page[UnitMemberRecord]:
        after = decode_name_cursor(cursor)
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            # F4-05: tenantadmin og enhedens aktive medlemmer (synlig enhed); ellers 404.
            await load_visible_unit(tx, principal, unit_type, unit_id)
            rows = await UnitMemberRepository(tx).list_page(unit_id, limit, after)
            return make_page(rows, limit, lambda r: (r.display_name, r.user_id))

    async def create_member(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        unit_type: UnitType,
        unit_id: uuid.UUID,
        request: IdempotentRequest,
        user_id: uuid.UUID,
        role: UnitRoleName,
        to_body: Callable[[UnitMemberRecord], JsonBody],
    ) -> MutationResponse:
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            await load_visible_unit(tx, principal, unit_type, unit_id)
            require_unit_members_manage(principal, unit_id)

            async def mutate() -> tuple[int, JsonBody]:
                if not await TenantMemberRepository(tx).is_active_user(user_id):
                    raise RequestValidationFailedError(
                        "body.userId", "userId must be an active user in the tenant"
                    )
                repo = UnitMemberRepository(tx)
                if await repo.get(unit_id, user_id) is not None:
                    raise AlreadyMemberError()  # F4-10: genaktivering via updateUnitMember
                await repo.create(unit_id, user_id, _TO_DB[role], principal.user_id)
                record = await repo.get(unit_id, user_id)
                if record is None:  # pragma: no cover
                    raise NotFoundError()
                await _audit(
                    tx,
                    principal,
                    ACTION_UNIT_MEMBERSHIP_CREATED,
                    unit_id,
                    user_id,
                    None,
                    _snapshot(record),
                )
                return 201, to_body(record)

            return await run_idempotent(tx, request, principal.user_id, mutate)

    async def update_member(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        unit_type: UnitType,
        unit_id: uuid.UUID,
        member_id: uuid.UUID,
        expected_version: int,
        changes: UnitMemberChanges,
    ) -> UnitMemberRecord:
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            unit = await load_visible_unit(tx, principal, unit_type, unit_id)
            require_unit_members_manage(principal, unit_id)
            repo = UnitMemberRepository(tx)
            before = await repo.get(unit_id, member_id)
            if before is None:
                raise NotFoundError()
            if before.version != expected_version:
                raise PreconditionFailedError()
            role_after = changes.role or api_unit_role(before.role)
            active_after = before.is_active if changes.is_active is None else changes.is_active
            ensure_primary_admin_kept(
                unit.primary_admin_user_id,
                member_id,
                role_after=role_after,
                is_active_after=active_after,
            )
            values: dict[str, Any] = {"granted_by": principal.user_id}
            if changes.role is not None:
                values["role"] = _TO_DB[changes.role]
            if changes.is_active is not None:
                values["is_active"] = changes.is_active
            result = await repo.update_if_version(unit_id, member_id, expected_version, values)
            if result.outcome is CasOutcome.NOT_FOUND:
                raise NotFoundError()
            if result.outcome is CasOutcome.VERSION_MISMATCH:
                raise PreconditionFailedError()
            after = await repo.get(unit_id, member_id)
            if after is None:  # pragma: no cover
                raise NotFoundError()
            await _audit(
                tx,
                principal,
                ACTION_UNIT_MEMBERSHIP_UPDATED,
                unit_id,
                member_id,
                _snapshot(before),
                _snapshot(after),
            )
            return after
