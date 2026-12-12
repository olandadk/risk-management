"""Tenantless identitetsopslag før tenantvalg (03 »Initial identity resolution«).

Må kun kaldes med en engine, hvis login-rolle er medlem af `risk_identity_resolver` (02b), og
kun med en identitet fra et valideret Entra-token. Funktionerne kaldes schema-kvalificeret;
ingen tabeller læses eller skrives direkte (CR-2026-12-12-fase3-identity, F3-01/F3-02).
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app.domain.identity import EntraIdentity
from app.infrastructure.db.enums import PreferredLanguage

# Primær profil = første efter tenant_name ASC, user_id ASC (F3-02).
_RESOLVE = text(
    "SELECT tenant_id, user_id, tenant_name, is_company_admin, "
    "       display_name, email, preferred_language::text AS preferred_language "
    "FROM risk_management.resolve_identity_tenants(:entra_tid, :entra_oid) "
    "ORDER BY tenant_name ASC, user_id ASC"
)
_UPDATE_LANGUAGE = text(
    "SELECT risk_management.update_identity_preferred_language("
    "  :entra_tid, :entra_oid, CAST(:language AS risk_management.preferred_language))"
)


@dataclass(frozen=True, slots=True)
class IdentityTenant:
    tenant_id: uuid.UUID
    user_id: uuid.UUID
    tenant_name: str
    is_company_admin: bool
    display_name: str
    email: str | None
    preferred_language: PreferredLanguage


def _params(identity: EntraIdentity) -> dict[str, uuid.UUID]:
    if not isinstance(identity, EntraIdentity):
        raise TypeError("identity skal være en EntraIdentity")
    return {"entra_tid": identity.entra_tenant_id, "entra_oid": identity.entra_object_id}


async def _resolve(connection: AsyncConnection, identity: EntraIdentity) -> list[IdentityTenant]:
    result = await connection.execute(_RESOLVE, _params(identity))
    return [
        IdentityTenant(
            tenant_id=row.tenant_id,
            user_id=row.user_id,
            tenant_name=row.tenant_name,
            is_company_admin=bool(row.is_company_admin),
            display_name=row.display_name,
            email=row.email,
            preferred_language=PreferredLanguage(row.preferred_language),
        )
        for row in result
    ]


async def resolve_identity_tenants(
    resolver_engine: AsyncEngine, identity: EntraIdentity
) -> list[IdentityTenant]:
    async with resolver_engine.connect() as connection, connection.begin():
        return await _resolve(connection, identity)


async def update_identity_preferred_language(
    resolver_engine: AsyncEngine, identity: EntraIdentity, language: PreferredLanguage
) -> list[IdentityTenant]:
    """Synkronisér sproget på alle aktive profiler og returnér de opdaterede profiler.

    Opdatering og efterfølgende opslag sker i samme transaktion (konsistent svar).
    """
    async with resolver_engine.connect() as connection, connection.begin():
        await connection.execute(
            _UPDATE_LANGUAGE, {**_params(identity), "language": PreferredLanguage(language).value}
        )
        return await _resolve(connection, identity)
