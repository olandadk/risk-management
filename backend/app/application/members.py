"""Tenantmedlemmer: listTenantMembers, createTenantMember, updateTenantMember (06 §6 Fase 4)
og anonymizeTenantUser (06 §6 Fase 12, F4-06; CR-2026-12-13-fase12-security-release).

Regler: CR-2026-12-12-fase4-organization (F4-01 version, F4-03 Entra tenant-ID, F4-05 læseadgang,
F4-07 sidste administrator) og F4-02 (`memberId` = `users.id`). Policy, CAS, idempotency og audit
kører i samme transaktion som medlemskabsvalideringen (IAM-009, IAM-010).
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.application.audit import (
    ACTION_TENANT_MEMBER_ANONYMIZED,
    ACTION_TENANT_MEMBER_CREATED,
    ACTION_TENANT_MEMBER_UPDATED,
    OBJECT_TENANT_MEMBER,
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
from app.domain.errors import NotFoundError, PreconditionFailedError
from app.domain.identity import EntraIdentity
from app.domain.organization import (
    AlreadyMemberError,
    AnonymizedProfileError,
    MemberState,
    anonymized_display_name,
    ensure_tenant_keeps_admin,
    require_non_blank,
)
from app.domain.policy import Permission, Principal, TenantRoleName, require
from app.infrastructure.db.enums import TenantRole, UserStatus
from app.infrastructure.db.repositories.audit import append_audit_event
from app.infrastructure.db.repositories.members import TenantMemberRecord, TenantMemberRepository
from app.infrastructure.db.repository import CasOutcome
from app.infrastructure.db.tenant_session import TenantSession

_TO_DB = {
    TenantRoleName.TENANT_ADMIN: TenantRole.TENANT_ADMIN,
    TenantRoleName.MEMBER: TenantRole.MEMBER,
}
_TO_API = {db: api for api, db in _TO_DB.items()}


def api_role(role: TenantRole) -> TenantRoleName:
    return _TO_API[role]


@dataclass(frozen=True, slots=True)
class NewTenantMember:
    entra_object_id: uuid.UUID
    display_name: str
    email: str | None
    role: TenantRoleName


@dataclass(frozen=True, slots=True)
class TenantMemberChanges:
    role: TenantRoleName | None = None
    is_active: bool | None = None


def _snapshot(record: TenantMemberRecord) -> dict[str, Any]:
    # Ingen personoplysninger i audit (IAM-014); objekt-ID identificerer profilen.
    return {"role": api_role(record.role).value, "isActive": record.is_active}


def _lifecycle_snapshot(record: TenantMemberRecord) -> dict[str, Any]:
    return {**_snapshot(record), "status": record.status.value}


async def _audit(
    tx: TenantSession,
    principal: Principal,
    action: str,
    user_id: uuid.UUID,
    before: dict[str, Any] | None,
    after: dict[str, Any],
) -> None:
    correlation_id, request_id = correlation_reference()
    await append_audit_event(
        tx,
        actor_user_id=principal.user_id,
        action_type=action,
        object_type=OBJECT_TENANT_MEMBER,
        object_id=user_id,
        before=before,
        after=after,
        correlation_id=correlation_id,
        request_id=request_id,
    )


class TenantMemberService:
    def __init__(self, contexts: TenantContextFactory) -> None:
        self._contexts = contexts

    async def list_members(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        tenant_id: uuid.UUID,
        limit: int,
        cursor: str | None,
    ) -> Page[TenantMemberRecord]:
        after = decode_name_cursor(cursor)
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            if tenant_id != principal.scope.tenant_id:
                raise NotFoundError()
            require(principal, Permission.TENANT_MEMBERS_READ)
            rows = await TenantMemberRepository(tx).list_page(limit, after)
            return make_page(rows, limit, lambda r: (r.display_name, r.user_id))

    async def create_member(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        tenant_id: uuid.UUID,
        request: IdempotentRequest,
        data: NewTenantMember,
        to_body: Callable[[TenantMemberRecord], JsonBody],
    ) -> MutationResponse:
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            if tenant_id != principal.scope.tenant_id:
                raise NotFoundError()
            require(principal, Permission.TENANT_MEMBERS_MANAGE)
            display_name = require_non_blank(data.display_name, "body.displayName")

            async def mutate() -> tuple[int, JsonBody]:
                repo = TenantMemberRepository(tx)
                # F4-03: tenantens Entra-directory, ellers administratorens eget tenant-ID.
                entra_tid = await repo.entra_directory_id() or identity.entra_tenant_id
                if await repo.identity_exists(entra_tid, data.entra_object_id):
                    raise AlreadyMemberError()
                user_id = await repo.create(
                    entra_tenant_id=entra_tid,
                    entra_object_id=data.entra_object_id,
                    display_name=display_name,
                    email=data.email,
                    role=_TO_DB[data.role],
                    granted_by=principal.user_id,
                )
                record = await repo.get(user_id)
                if record is None:  # pragma: no cover – netop oprettet
                    raise NotFoundError()
                await _audit(
                    tx, principal, ACTION_TENANT_MEMBER_CREATED, user_id, None, _snapshot(record)
                )
                return 201, to_body(record)

            return await run_idempotent(tx, request, principal.user_id, mutate)

    async def update_member(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        tenant_id: uuid.UUID,
        member_id: uuid.UUID,
        expected_version: int,
        changes: TenantMemberChanges,
    ) -> TenantMemberRecord:
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            if tenant_id != principal.scope.tenant_id:
                raise NotFoundError()
            require(principal, Permission.TENANT_MEMBERS_MANAGE)
            repo = TenantMemberRepository(tx)
            await repo.lock_admin_changes()
            before = await repo.get(member_id)
            if before is None:
                raise NotFoundError()
            if before.version != expected_version:
                raise PreconditionFailedError()
            if before.status == UserStatus.ANONYMIZED:
                raise AnonymizedProfileError()

            role_after = changes.role or api_role(before.role)
            active_after = before.is_active if changes.is_active is None else changes.is_active
            ensure_tenant_keeps_admin(
                await repo.active_admin_ids(), member_id, MemberState(role_after, active_after)
            )

            values: dict[str, Any] = {}
            if active_after != before.is_active:
                values = (
                    {"status": UserStatus.ACTIVE, "deactivated_at": None}
                    if active_after
                    else {"status": UserStatus.DEACTIVATED, "deactivated_at": await repo.now()}
                )
            result = await repo.update_if_version(member_id, expected_version, values)
            if result.outcome is CasOutcome.NOT_FOUND:
                raise NotFoundError()
            if result.outcome is CasOutcome.VERSION_MISMATCH:
                raise PreconditionFailedError()
            if role_after != api_role(before.role):
                await repo.set_role(member_id, _TO_DB[role_after], principal.user_id)

            after = await repo.get(member_id)
            if after is None:  # pragma: no cover
                raise NotFoundError()
            await _audit(
                tx,
                principal,
                ACTION_TENANT_MEMBER_UPDATED,
                member_id,
                _snapshot(before),
                _snapshot(after),
            )
            return after

    async def anonymize_member(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        tenant_id: uuid.UUID,
        user_id: uuid.UUID,
        request: IdempotentRequest,
        reason: str,
    ) -> MutationResponse:
        """Irreversibel GDPR-anonymisering af en tenantbruger (IAM-014, UX-018, F4-06).

        Kun virksomhedsadministrator. Allerede anonymiseret eller sidste aktive TENANT_ADMIN →
        409 (F12-01). Profil, `user_anonymization_events` og audit ændres i samme transaktion;
        historik bevarer `users.id` som anonym reference. Begrundelsen gemmes kun i
        `user_anonymization_events` (F12-04).
        """
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            if tenant_id != principal.scope.tenant_id:
                raise NotFoundError()
            require(principal, Permission.TENANT_MEMBERS_MANAGE)
            clean_reason = require_non_blank(reason, "body.reason").strip()

            async def mutate() -> tuple[int, JsonBody]:
                repo = TenantMemberRepository(tx)
                await repo.lock_admin_changes()
                before = await repo.get(user_id)
                if before is None:
                    raise NotFoundError()
                if before.status == UserStatus.ANONYMIZED:
                    raise AnonymizedProfileError()
                ensure_tenant_keeps_admin(
                    await repo.active_admin_ids(),
                    user_id,
                    MemberState(api_role(before.role), is_active=False),
                )
                label = anonymized_display_name(user_id)
                if not await repo.anonymize(
                    user_id,
                    display_name=label,
                    performed_by=principal.user_id,
                    reason=clean_reason,
                ):  # pragma: no cover – udelukket af lås og statuskontrol ovenfor
                    raise AnonymizedProfileError()
                await repo.scrub_stored_responses(
                    user_id, display_name=before.display_name, email=before.email, label=label
                )
                after = await repo.get(user_id)
                if after is None:  # pragma: no cover
                    raise NotFoundError()
                await _audit(
                    tx,
                    principal,
                    ACTION_TENANT_MEMBER_ANONYMIZED,
                    user_id,
                    _lifecycle_snapshot(before),
                    _lifecycle_snapshot(after),
                )
                return 200, {"success": True}

            return await run_idempotent(tx, request, principal.user_id, mutate)
