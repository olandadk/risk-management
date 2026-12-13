"""Tenantkonfiguration: `tenants` + `tenant_branding` (04 Tenant/TenantUpdate).

`tenants` har ingen `tenant_id`-kolonne (id = tenant), så repositoryet filtrerer på
`tenants.id = scope.tenant_id`. `version` i API'et = `tenants.row_version` (ADR-0001).
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert

from app.infrastructure.db.enums import TenantStatus
from app.infrastructure.db.models import Tenant, TenantBranding
from app.infrastructure.db.repository import CasOutcome, CasResult
from app.infrastructure.db.tenant_session import TenantSession


@dataclass(frozen=True, slots=True)
class TenantRecord:
    id: uuid.UUID
    name: str
    entra_directory_id: uuid.UUID | None
    is_active: bool
    logo_url: str | None
    primary_color: str | None
    created_at: datetime
    onboarding_completed_at: datetime | None
    version: int


class TenantConfigRepository:
    def __init__(self, tx: TenantSession) -> None:
        self._tx = tx

    @property
    def _tenant_id(self) -> uuid.UUID:
        return self._tx.scope.tenant_id

    async def get(self) -> TenantRecord | None:
        row = (
            await self._tx.session.execute(
                select(
                    Tenant.id,
                    Tenant.name,
                    Tenant.entra_directory_id,
                    Tenant.status,
                    Tenant.created_at,
                    Tenant.onboarding_completed_at,
                    Tenant.row_version,
                    TenantBranding.logo_url,
                    TenantBranding.primary_color,
                )
                .outerjoin(TenantBranding, TenantBranding.tenant_id == Tenant.id)
                .where(Tenant.id == self._tenant_id)
            )
        ).one_or_none()
        if row is None:
            return None
        return TenantRecord(
            id=row.id,
            name=row.name,
            entra_directory_id=row.entra_directory_id,
            is_active=row.status == TenantStatus.ACTIVE,
            logo_url=row.logo_url,
            primary_color=row.primary_color,
            created_at=row.created_at,
            onboarding_completed_at=row.onboarding_completed_at,
            version=int(row.row_version),
        )

    async def update_if_version(self, expected_version: int, name: str | None) -> CasResult:
        """Atomisk CAS på `tenants.row_version`. Uden nyt navn sættes `name = name`, så
        versionen alligevel øges af `bump_row_version` (fx ved ren brandingændring)."""
        if expected_version < 1:
            raise ValueError("expected_version skal være ≥ 1")
        new_version = await self._tx.session.scalar(
            update(Tenant)
            .where(Tenant.id == self._tenant_id, Tenant.row_version == expected_version)
            .values(name=name if name is not None else Tenant.name)
            .returning(Tenant.row_version)
            .execution_options(synchronize_session=False)
        )
        if new_version is not None:
            return CasResult(CasOutcome.UPDATED, int(new_version))
        exists = await self._tx.session.scalar(
            select(Tenant.row_version).where(Tenant.id == self._tenant_id)
        )
        return CasResult(CasOutcome.NOT_FOUND if exists is None else CasOutcome.VERSION_MISMATCH)

    async def upsert_branding(self, values: Mapping[str, Any], updated_by: uuid.UUID) -> None:
        """Indsæt eller opdatér kun de angivne felter (`logo_url`, `primary_color`)."""
        allowed = {"logo_url", "primary_color"}
        if not values or set(values) - allowed:
            raise ValueError("Kun logo_url/primary_color kan sættes")
        stmt = insert(TenantBranding).values(
            tenant_id=self._tenant_id, updated_by=updated_by, **values
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[TenantBranding.tenant_id],
            set_={**values, "updated_by": updated_by},
        )
        await self._tx.session.execute(stmt)

    async def mark_onboarding_completed(self) -> bool:
        """Sæt `onboarding_completed_at = now()` (F11-02). `row_version` øges af triggeren.
        Returnerer False, hvis tenantrækken ikke er synlig."""
        updated = await self._tx.session.scalar(
            update(Tenant)
            .where(Tenant.id == self._tenant_id)
            .values(onboarding_completed_at=func.now())
            .returning(Tenant.id)
            .execution_options(synchronize_session=False)
        )
        return updated is not None
