"""Use case: leverandørstyret provisionering af tenant og første TENANT_ADMIN (ONB-007).

CR-2026-12-14-onb007-tenant-provisioning (godkendt B1–B6). Ingen HTTP-flade; kaldes kun af
operatørkommandoen `python -m app.provisioning`.

Forløb:
1. Idempotens: `resolve_identity_tenants(tid, oid)` (resolver-rollen) finder administratorens
   aktive profiler. For hver profil læses *kun den tenants egen række* under dens kontekst. Har
   en tenant samme kode, directory og app-model, og er profilen virksomhedsadministrator, er
   provisioneringen allerede sket (`already_provisioned`; intet skrives).
2. Ellers én transaktion med runtime-rollen og `app.tenant_id = <nyt id>`: tenant (fastlåst
   skabelonversion, B4), profil, TENANT_ADMIN-rolle og audit (`tenant.provisioned`,
   `tenant_member.created`). Unik-brud → `ProvisioningConflictError`, og transaktionen rulles
   tilbage (ingen delvise rækker).
"""

import logging
import uuid
from dataclasses import dataclass
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.application.audit import (
    ACTION_TENANT_MEMBER_CREATED,
    ACTION_TENANT_PROVISIONED,
    OBJECT_TENANT,
    OBJECT_TENANT_MEMBER,
)
from app.domain.errors import ConflictError
from app.domain.provisioning import (
    NoPublishedTemplateError,
    ProvisioningConflictError,
    TenantProvisioningRequest,
)
from app.domain.tenant_scope import TenantScope
from app.infrastructure.db.enums import PreferredLanguage
from app.infrastructure.db.identity import resolve_identity_tenants
from app.infrastructure.db.repositories.audit import append_audit_event
from app.infrastructure.db.repositories.provisioning import ProvisioningRepository
from app.infrastructure.db.tenant_session import tenant_transaction

logger = logging.getLogger(__name__)

ProvisioningOutcome = Literal["created", "already_provisioned"]


@dataclass(frozen=True, slots=True)
class ProvisioningResult:
    result: ProvisioningOutcome
    tenant_id: uuid.UUID
    admin_user_id: uuid.UUID


def _correlation(raw: str | None) -> tuple[uuid.UUID | None, str | None]:
    """Som `correlation_reference`: UUID → correlation_id, rå værdi → request_id."""
    if not raw:
        return None, None
    try:
        return uuid.UUID(raw), raw
    except ValueError:
        return None, raw[:100]


class TenantProvisioningService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        resolver_engine: AsyncEngine,
    ) -> None:
        self._sessions = session_factory
        self._resolver = resolver_engine

    async def provision(
        self, request: TenantProvisioningRequest, *, correlation: str | None = None
    ) -> ProvisioningResult:
        existing = await self._find_existing(request)
        if existing is not None:
            logger.info(
                "tenant already provisioned",
                extra={"fields": {"tenantId": str(existing.tenant_id)}},
            )
            return existing
        return await self._create(request, correlation)

    async def _find_existing(self, request: TenantProvisioningRequest) -> ProvisioningResult | None:
        profiles = await resolve_identity_tenants(self._resolver, request.admin_identity)
        for profile in profiles:
            # Scope = en tenant, som den verificerede identitet allerede har en aktiv profil i.
            async with tenant_transaction(self._sessions, TenantScope(profile.tenant_id)) as tx:
                identity = await ProvisioningRepository(tx).tenant_identity()
            if (
                identity is not None
                and profile.is_company_admin
                and identity.code == request.code
                and identity.entra_directory_id == request.entra_directory_id
                and identity.entra_client_id == request.dedicated_entra_client_id
                and identity.uses_central_saas_app == request.uses_central_saas_app
            ):
                return ProvisioningResult("already_provisioned", profile.tenant_id, profile.user_id)
        return None

    async def _create(
        self, request: TenantProvisioningRequest, correlation: str | None
    ) -> ProvisioningResult:
        tenant_id = uuid.uuid4()
        # Nyt, server-genereret tenant-ID: konteksten tillader kun at indsætte netop denne tenant.
        scope = TenantScope(tenant_id)
        correlation_id, request_id = _correlation(correlation)
        try:
            async with tenant_transaction(self._sessions, scope) as tx:
                repo = ProvisioningRepository(tx)
                template_id = await repo.latest_published_template_id()
                if template_id is None:
                    raise NoPublishedTemplateError()
                await repo.insert_tenant(
                    code=request.code,
                    name=request.name,
                    entra_directory_id=request.entra_directory_id,
                    entra_client_id=request.dedicated_entra_client_id,
                    uses_central_saas_app=request.uses_central_saas_app,
                    template_version_id=template_id,
                )
                admin_user_id = await repo.insert_first_admin(
                    entra_tenant_id=request.entra_directory_id,
                    entra_object_id=request.admin_object_id,
                    display_name=request.admin_display_name,
                    email=request.admin_email,
                    preferred_language=PreferredLanguage(request.admin_language),
                )
                # Ingen personoplysninger i audit (IAM-014, F12-04): kun koder, ID'er og roller.
                await append_audit_event(
                    tx,
                    actor_user_id=None,
                    action_type=ACTION_TENANT_PROVISIONED,
                    object_type=OBJECT_TENANT,
                    object_id=tenant_id,
                    before=None,
                    after={
                        "code": request.code,
                        "name": request.name,
                        "entraDirectoryId": str(request.entra_directory_id),
                        "usesCentralSaasApp": request.uses_central_saas_app,
                        "templateVersionId": str(template_id),
                    },
                    correlation_id=correlation_id,
                    request_id=request_id,
                )
                await append_audit_event(
                    tx,
                    actor_user_id=None,
                    action_type=ACTION_TENANT_MEMBER_CREATED,
                    object_type=OBJECT_TENANT_MEMBER,
                    object_id=admin_user_id,
                    before=None,
                    after={"role": "TENANT_ADMIN", "isActive": True},
                    correlation_id=correlation_id,
                    request_id=request_id,
                )
        except ConflictError:
            raise ProvisioningConflictError() from None
        logger.info("tenant provisioned", extra={"fields": {"tenantId": str(tenant_id)}})
        return ProvisioningResult("created", tenant_id, admin_user_id)
