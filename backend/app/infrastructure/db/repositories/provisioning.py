"""Persistens for leverandørprovisionering (ONB-007; CR-2026-12-14-onb007-tenant-provisioning).

Køres i en `tenant_transaction` for det *nye* tenant-ID: 02-policyen `tenant_scope_tenants`
(`WITH CHECK id = app.tenant_id`) tillader runtime-rollen at indsætte præcis denne tenant og
intet andet. Ingen forespørgsel læser andre tenants; unikhed (`uq_tenant_code`,
`uq_tenant_entra_directory`) håndhæves af databasen og oversættes til `ConflictError`.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import select

from app.infrastructure.db.enums import PreferredLanguage, TemplateStatus, TenantRole
from app.infrastructure.db.models import ProductTemplateVersion, Tenant, TenantUserRole, User
from app.infrastructure.db.tenant_session import TenantSession


@dataclass(frozen=True, slots=True)
class ProvisionedTenantIdentity:
    code: str
    entra_directory_id: uuid.UUID | None
    entra_client_id: uuid.UUID | None
    uses_central_saas_app: bool


class ProvisioningRepository:
    def __init__(self, tx: TenantSession) -> None:
        self._tx = tx
        self._tenant_id = tx.scope.tenant_id

    async def latest_published_template_id(self) -> uuid.UUID | None:
        """B4: seneste publicerede produktskabelon (global, SELECT-grant i 02b)."""
        latest = await self._tx.session.scalar(
            select(ProductTemplateVersion.id)
            .where(ProductTemplateVersion.status == TemplateStatus.PUBLISHED)
            .order_by(ProductTemplateVersion.version_no.desc())
            .limit(1)
        )
        return None if latest is None else uuid.UUID(str(latest))

    async def insert_tenant(
        self,
        *,
        code: str,
        name: str,
        entra_directory_id: uuid.UUID,
        entra_client_id: uuid.UUID | None,
        uses_central_saas_app: bool,
        template_version_id: uuid.UUID,
    ) -> None:
        # status = 'active' og onboarding_completed_at = NULL via 02-standardværdier (ONB-002).
        self._tx.session.add(
            Tenant(
                id=self._tenant_id,
                code=code,
                name=name,
                entra_directory_id=entra_directory_id,
                entra_client_id=entra_client_id,
                uses_central_saas_app=uses_central_saas_app,
                template_version_id=template_version_id,
            )
        )
        await self._tx.session.flush()

    async def insert_first_admin(
        self,
        *,
        entra_tenant_id: uuid.UUID,
        entra_object_id: uuid.UUID,
        display_name: str,
        email: str | None,
        preferred_language: PreferredLanguage,
    ) -> uuid.UUID:
        user = User(
            tenant_id=self._tenant_id,
            entra_tenant_id=entra_tenant_id,
            entra_object_id=entra_object_id,
            display_name=display_name,
            email=email,
            preferred_language=preferred_language,
        )
        self._tx.session.add(user)
        await self._tx.session.flush()
        # granted_by = NULL: leverandøren har ingen profil i tenanten.
        self._tx.session.add(
            TenantUserRole(
                tenant_id=self._tenant_id,
                user_id=user.id,
                role=TenantRole.TENANT_ADMIN,
                granted_by=None,
            )
        )
        await self._tx.session.flush()
        return user.id

    async def tenant_identity(self) -> ProvisionedTenantIdentity | None:
        """Den aktuelle tenants egne nøglefelter (RLS: kun `app.tenant_id`)."""
        row = (
            await self._tx.session.execute(
                select(
                    Tenant.code,
                    Tenant.entra_directory_id,
                    Tenant.entra_client_id,
                    Tenant.uses_central_saas_app,
                ).where(Tenant.id == self._tenant_id)
            )
        ).one_or_none()
        if row is None:
            return None
        return ProvisionedTenantIdentity(
            code=row.code,
            entra_directory_id=row.entra_directory_id,
            entra_client_id=row.entra_client_id,
            uses_central_saas_app=bool(row.uses_central_saas_app),
        )
