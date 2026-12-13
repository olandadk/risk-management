"""Tenantkontekst for tenant-scopede requests (06 §6 Fase 3; ORG-006; 03 pkt. 4).

`X-Tenant-ID` er kun en selector. I én eksplicit transaktion sættes den valgte tenant som
transaktionslokal `app.tenant_id` (RLS), den verificerede identitets aktive profil slås op, og
først derefter konstrueres `TenantScope`, `TenantSession` og `Principal`. Use casen kører i den
samme transaktion, så et deaktiveret eller fjernet medlemskab afskærer adgang med det samme.
Ukendt tenant, fremmed tenant eller manglende profil giver `NotFoundError` (404, ingen lækage).
"""

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from types import MappingProxyType

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.errors import NotFoundError
from app.domain.identity import EntraIdentity
from app.domain.policy import Principal, TenantRoleName, UnitRoleName
from app.domain.tenant_scope import TenantScope
from app.infrastructure.db.enums import TenantRole, UnitRole
from app.infrastructure.db.repositories.membership import find_active_membership
from app.infrastructure.db.tenant_session import TenantSession, selected_tenant_transaction

_TENANT_ROLE = {
    TenantRole.TENANT_ADMIN: TenantRoleName.TENANT_ADMIN,
    TenantRole.MEMBER: TenantRoleName.MEMBER,
}
_UNIT_ROLE = {UnitRole.UNIT_ADMIN: UnitRoleName.UNIT_ADMIN, UnitRole.USER: UnitRoleName.USER}


class TenantContextFactory:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession] | None) -> None:
        self._session_factory = session_factory

    @asynccontextmanager
    async def open(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        *,
        isolation_level: str | None = None,
    ) -> AsyncIterator[tuple[TenantSession, Principal]]:
        if self._session_factory is None:
            raise RuntimeError("Runtime-databasen er ikke konfigureret")
        async with selected_tenant_transaction(
            self._session_factory, selected_tenant_id, isolation_level=isolation_level
        ) as session:
            record = await find_active_membership(session, selected_tenant_id, identity)
            if record is None:
                raise NotFoundError()
            scope = TenantScope(selected_tenant_id)
            principal = Principal(
                scope=scope,
                user_id=record.user_id,
                # En profil uden tenant_admin-rolle er MEMBER (04 TenantRole).
                tenant_roles=frozenset(_TENANT_ROLE[r] for r in record.tenant_roles)
                or frozenset({TenantRoleName.MEMBER}),
                unit_roles=MappingProxyType(
                    {unit: _UNIT_ROLE[role] for unit, role in record.unit_roles.items()}
                ),
            )
            yield TenantSession(session=session, scope=scope), principal
