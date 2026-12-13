"""getTenant, updateTenant (06 §6 Fase 3; ADR-0001; CR-2026-12-12-fase3-identity pkt. 4) og
completeTenantOnboarding (06 §6 Fase 11; F5-11; CR-2026-12-13-fase11-ux-completion)."""

import uuid
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from app.application.audit import (
    ACTION_TENANT_ONBOARDING_COMPLETED,
    ACTION_TENANT_ONBOARDING_SKIPPED,
    ACTION_TENANT_UPDATED,
    OBJECT_TENANT,
    correlation_reference,
)
from app.application.idempotency import (
    IdempotentRequest,
    JsonBody,
    MutationResponse,
    run_idempotent,
)
from app.application.tenant_context import TenantContextFactory
from app.domain.errors import (
    NotFoundError,
    PreconditionFailedError,
    RequestValidationFailedError,
)
from app.domain.identity import EntraIdentity
from app.domain.policy import Permission, require
from app.infrastructure.db.repositories.audit import append_audit_event
from app.infrastructure.db.repositories.tenants import TenantConfigRepository, TenantRecord
from app.infrastructure.db.repository import CasOutcome

# Sentinel: feltet var ikke med i PATCH-body (adskilt fra eksplicit null).
UNSET: Any = object()


@dataclass(frozen=True, slots=True)
class TenantChanges:
    name: str | None = UNSET
    logo_url: str | None = UNSET
    primary_color: str | None = UNSET


def _validate(changes: TenantChanges) -> dict[str, Any]:
    """Domænevalidering ud over OpenAPI-schemaet; spejler constraints i 02."""
    if changes.name is not UNSET and (changes.name is None or not changes.name.strip()):
        raise RequestValidationFailedError("body.name", "Name must not be blank")
    branding: dict[str, Any] = {}
    if changes.logo_url is not UNSET:
        if changes.logo_url is not None:
            parts = urlsplit(changes.logo_url)
            # 02 ck_branding_logo_url: kun https.
            if parts.scheme.lower() != "https" or not parts.netloc:
                raise RequestValidationFailedError(
                    "body.branding.logoUrl", "Logo URL must be an absolute https URL"
                )
        branding["logo_url"] = changes.logo_url
    if changes.primary_color is not UNSET:
        if changes.primary_color is None:
            # F3-04: tenant_branding.primary_color er NOT NULL.
            raise RequestValidationFailedError(
                "body.branding.primaryColor", "Primary color cannot be cleared"
            )
        branding["primary_color"] = changes.primary_color
    return branding


def _snapshot(record: TenantRecord) -> dict[str, Any]:
    return {
        "name": record.name,
        "branding": {"logoUrl": record.logo_url, "primaryColor": record.primary_color},
    }


class TenantService:
    def __init__(self, contexts: TenantContextFactory) -> None:
        self._contexts = contexts

    async def get_tenant(
        self, identity: EntraIdentity, selected_tenant_id: uuid.UUID, tenant_id: uuid.UUID
    ) -> TenantRecord:
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            if tenant_id != principal.scope.tenant_id:
                raise NotFoundError()
            require(principal, Permission.TENANT_READ)
            record = await TenantConfigRepository(tx).get()
            if record is None:
                raise NotFoundError()
            return record

    async def update_tenant(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        tenant_id: uuid.UUID,
        expected_version: int,
        changes: TenantChanges,
    ) -> TenantRecord:
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            if tenant_id != principal.scope.tenant_id:
                raise NotFoundError()
            require(principal, Permission.TENANT_UPDATE)
            branding = _validate(changes)
            repo = TenantConfigRepository(tx)
            before = await repo.get()
            if before is None:
                raise NotFoundError()
            if before.version != expected_version:
                # `before` er læst i samme transaktion; lykkes CAS'en nedenfor, er den præcis den
                # version, der blev erstattet (audit-»før« er dermed konsistent).
                raise PreconditionFailedError()

            result = await repo.update_if_version(
                expected_version, None if changes.name is UNSET else changes.name
            )
            if result.outcome is CasOutcome.NOT_FOUND:
                raise NotFoundError()
            if result.outcome is CasOutcome.VERSION_MISMATCH:
                raise PreconditionFailedError()
            if branding:
                await repo.upsert_branding(branding, updated_by=principal.user_id)

            after = await repo.get()
            if after is None:  # pragma: no cover – rækken blev netop opdateret
                raise NotFoundError()
            correlation_id, request_id = correlation_reference()
            await append_audit_event(
                tx,
                actor_user_id=principal.user_id,
                action_type=ACTION_TENANT_UPDATED,
                object_type=OBJECT_TENANT,
                object_id=after.id,
                before=_snapshot(before),
                after=_snapshot(after),
                correlation_id=correlation_id,
                request_id=request_id,
            )
            return after

    async def complete_onboarding(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        tenant_id: uuid.UUID,
        request: IdempotentRequest,
        skipped: bool,
    ) -> MutationResponse:
        """Markér opsætningsguiden afsluttet eller sprunget over (ONB-002–ONB-004, UX-A40).

        Kun virksomhedsadministrator (CR-2026-12-03; 01 §5.3). Begge varianter sætter
        `onboarding_completed_at`; forskellen fremgår af audit (F11-02). Guiden kan genåbnes,
        og et nyt kald registrerer det seneste tidspunkt.
        """
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            if tenant_id != principal.scope.tenant_id:
                raise NotFoundError()
            require(principal, Permission.TENANT_UPDATE)

            async def mutate() -> tuple[int, JsonBody]:
                if not await TenantConfigRepository(tx).mark_onboarding_completed():
                    raise NotFoundError()
                correlation_id, request_id = correlation_reference()
                await append_audit_event(
                    tx,
                    actor_user_id=principal.user_id,
                    action_type=(
                        ACTION_TENANT_ONBOARDING_SKIPPED
                        if skipped
                        else ACTION_TENANT_ONBOARDING_COMPLETED
                    ),
                    object_type=OBJECT_TENANT,
                    object_id=principal.scope.tenant_id,
                    before=None,
                    after={"skipped": skipped},
                    correlation_id=correlation_id,
                    request_id=request_id,
                )
                return 200, {"success": True}

            return await run_idempotent(tx, request, principal.user_id, mutate)
