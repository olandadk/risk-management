"""Opslag af den verificerede identitets profil i den valgte tenant (medlemskabsvalidering).

Kører i `selected_tenant_transaction`: RLS begrænser til den valgte tenant, og forespørgslerne
filtrerer desuden eksplicit på tenant-ID. Kun aktive profiler i aktive tenants tæller – samme
regel som `resolve_identity_tenants` (02).
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.identity import EntraIdentity
from app.infrastructure.db.enums import TenantRole, TenantStatus, UnitRole, UserStatus
from app.infrastructure.db.models import Tenant, TenantUserRole, UnitMembership, User


@dataclass(frozen=True, slots=True)
class MembershipRecord:
    user_id: uuid.UUID
    tenant_roles: frozenset[TenantRole]
    unit_roles: dict[uuid.UUID, UnitRole]


async def find_active_membership(
    session: AsyncSession, tenant_id: uuid.UUID, identity: EntraIdentity
) -> MembershipRecord | None:
    user_id = await session.scalar(
        select(User.id)
        .join(Tenant, Tenant.id == User.tenant_id)
        .where(
            User.tenant_id == tenant_id,
            Tenant.id == tenant_id,
            User.entra_tenant_id == identity.entra_tenant_id,
            User.entra_object_id == identity.entra_object_id,
            User.status == UserStatus.ACTIVE,
            Tenant.status == TenantStatus.ACTIVE,
        )
    )
    if user_id is None:
        return None
    roles = await session.scalars(
        select(TenantUserRole.role).where(
            TenantUserRole.tenant_id == tenant_id, TenantUserRole.user_id == user_id
        )
    )
    units = await session.execute(
        select(UnitMembership.unit_id, UnitMembership.role).where(
            UnitMembership.tenant_id == tenant_id,
            UnitMembership.user_id == user_id,
            UnitMembership.is_active.is_(True),
        )
    )
    return MembershipRecord(
        user_id=user_id,
        tenant_roles=frozenset(roles),
        unit_roles={unit_id: role for unit_id, role in units.tuples()},
    )
