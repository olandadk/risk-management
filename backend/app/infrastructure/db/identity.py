"""Tenantless identitetsopslag før tenantvalg (03 »Initial identity resolution«).

Må kun kaldes med en engine, hvis login-rolle er medlem af `risk_identity_resolver`
(02b), og kun efter at Entra-tokenets signatur, issuer, audience, `tid` og `oid` er
valideret (Fase 3). Funktionen kaldes schema-kvalificeret; ingen tabeller læses direkte.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

_RESOLVE = text(
    "SELECT tenant_id, user_id, tenant_name, is_company_admin "
    "FROM risk_management.resolve_identity_tenants(:entra_tid, :entra_oid) "
    "ORDER BY tenant_name, tenant_id"
)


@dataclass(frozen=True, slots=True)
class IdentityTenant:
    tenant_id: uuid.UUID
    user_id: uuid.UUID
    tenant_name: str
    is_company_admin: bool


async def resolve_identity_tenants(
    resolver_engine: AsyncEngine, entra_tenant_id: uuid.UUID, entra_object_id: uuid.UUID
) -> list[IdentityTenant]:
    if not isinstance(entra_tenant_id, uuid.UUID) or not isinstance(entra_object_id, uuid.UUID):
        raise TypeError("Entra tid/oid skal være uuid.UUID")
    async with resolver_engine.connect() as connection, connection.begin():
        result = await connection.execute(
            _RESOLVE, {"entra_tid": entra_tenant_id, "entra_oid": entra_object_id}
        )
        return [
            IdentityTenant(
                tenant_id=row.tenant_id,
                user_id=row.user_id,
                tenant_name=row.tenant_name,
                is_company_admin=bool(row.is_company_admin),
            )
            for row in result
        ]
