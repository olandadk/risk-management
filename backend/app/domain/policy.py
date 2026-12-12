"""Central autorisationspolicy (06 §3.2, §6 Fase 3; IAM-009).

Policy-laget afgør adgang ud fra en server-side opbygget `Principal` – aldrig ud fra
klientens påstande. Tenantmedlemskab er allerede valideret, når en `Principal` findes; manglende
medlemskab giver 404 tidligere i kæden (ingen informationslækage).

Kun tilladelser for implementerede operationer er defineret. Nye tilladelser tilføjes i de
faser, hvor operationerne bygges, og skal kunne spores til 01 §5.3 / 05 §3.3.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType

from app.domain.errors import AccessDeniedError
from app.domain.tenant_scope import TenantScope


class TenantRoleName(StrEnum):
    """Tenantroller (04 TenantRole). Ingen Viewer-rolle (06 §3.4)."""

    TENANT_ADMIN = "TENANT_ADMIN"
    MEMBER = "MEMBER"


class UnitRoleName(StrEnum):
    """Enhedsroller (04 UnitRole)."""

    UNIT_ADMIN = "UNIT_ADMIN"
    USER = "USER"


class Permission(StrEnum):
    # CR-2026-12-12-fase3-identity pkt. 4 (F3-04).
    TENANT_READ = "tenant:read"
    TENANT_UPDATE = "tenant:update"


@dataclass(frozen=True, slots=True)
class Principal:
    """Den autentificerede brugers validerede profil i præcis én tenant (IAM-011)."""

    scope: TenantScope
    user_id: uuid.UUID
    tenant_roles: frozenset[TenantRoleName]
    # Kun aktive enhedsmedlemskaber (unit_memberships.is_active) – IAM-005/IAM-006.
    unit_roles: Mapping[uuid.UUID, UnitRoleName] = field(
        default_factory=lambda: MappingProxyType({})
    )

    @property
    def is_tenant_admin(self) -> bool:
        return TenantRoleName.TENANT_ADMIN in self.tenant_roles

    def unit_role(self, unit_id: uuid.UUID) -> UnitRoleName | None:
        return self.unit_roles.get(unit_id)


def is_allowed(principal: Principal, permission: Permission) -> bool:
    match permission:
        case Permission.TENANT_READ:
            # Alle aktive medlemmer af den valgte tenant (F3-04).
            return True
        case Permission.TENANT_UPDATE:
            # Virksomhedsopsætning er kun for virksomhedsadministrator (01 §5.3, 05 §3.1).
            return principal.is_tenant_admin


def require(principal: Principal, permission: Permission) -> None:
    if not is_allowed(principal, permission):
        raise AccessDeniedError()
