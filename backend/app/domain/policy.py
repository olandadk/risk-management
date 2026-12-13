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
    # CR-2026-12-12-fase4-organization pkt. 3 (F4-05); 01 §5.3, 05 §3.3.
    TENANT_MEMBERS_READ = "tenant-members:read"
    TENANT_MEMBERS_MANAGE = "tenant-members:manage"
    UNITS_MANAGE = "units:manage"
    # CR-2026-12-12-fase5-catalogs-matrix (F5-04); 05 §3.3, MAT-016.
    TENANT_CATALOGS_READ = "tenant-catalogs:read"
    TENANT_CATALOGS_MANAGE = "tenant-catalogs:manage"
    TENANT_MATRIX_MANAGE = "tenant-matrix:manage"
    # CR-2026-12-13-fase8-dashboard-audit (F8-08); 04 listAuditEvents, 01 §27.
    AUDIT_READ = "audit:read"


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

    @property
    def is_any_unit_admin(self) -> bool:
        return UnitRoleName.UNIT_ADMIN in self.unit_roles.values()


def is_allowed(principal: Principal, permission: Permission) -> bool:
    match permission:
        case Permission.TENANT_READ | Permission.TENANT_CATALOGS_READ:
            # Alle aktive medlemmer af den valgte tenant (F3-04; F5-04: OBJ-003, CAT-002, MAT-011).
            return True
        case Permission.TENANT_UPDATE:
            # Virksomhedsopsætning er kun for virksomhedsadministrator (01 §5.3, 05 §3.1).
            return principal.is_tenant_admin
        case Permission.TENANT_MEMBERS_READ:
            # F4-05: tenantadmin og enhedsadministratorer (tilføj tenantbruger, UX-018).
            return principal.is_tenant_admin or principal.is_any_unit_admin
        case (
            Permission.TENANT_MEMBERS_MANAGE
            | Permission.UNITS_MANAGE
            | Permission.TENANT_CATALOGS_MANAGE
            | Permission.TENANT_MATRIX_MANAGE
            | Permission.AUDIT_READ
        ):
            # ORG-012, IAM-003, CAT-001, MAT-016, 05 §3.3 og tenant-audit (04): kun
            # virksomhedsadministrator; enhedsadministratorer har ingen tenantbred audit.
            return principal.is_tenant_admin


def require(principal: Principal, permission: Permission) -> None:
    if not is_allowed(principal, permission):
        raise AccessDeniedError()


# --------------------------------------------------------------------------- enheder (Fase 4)


def can_see_unit(principal: Principal, unit_id: uuid.UUID, *, unit_is_active: bool) -> bool:
    """F4-05: tenantadmin ser alle enheder; andre kun aktive enheder med aktivt medlemskab.

    En usynlig enhed behandles som ikke-eksisterende (404, UX-A03).
    """
    if principal.is_tenant_admin:
        return True
    return unit_is_active and principal.unit_role(unit_id) is not None


def can_manage_unit_members(principal: Principal, unit_id: uuid.UUID) -> bool:
    """05 §3.3 »Administrér enhedsmedlemmer«: tenantadmin eller enhedens aktive UNIT_ADMIN."""
    return principal.is_tenant_admin or principal.unit_role(unit_id) is UnitRoleName.UNIT_ADMIN


def require_unit_members_manage(principal: Principal, unit_id: uuid.UUID) -> None:
    if not can_manage_unit_members(principal, unit_id):
        raise AccessDeniedError()


def can_manage_unit_configuration(principal: Principal, unit_id: uuid.UUID) -> bool:
    """05 §3.3 »Redigér lokale kataloger« og »Opret/redigér lokal matrix« (F5-04, MAT-016)."""
    return can_manage_unit_members(principal, unit_id)


def require_unit_configuration_manage(principal: Principal, unit_id: uuid.UUID) -> None:
    if not can_manage_unit_configuration(principal, unit_id):
        raise AccessDeniedError()


# --------------------------------------------------------------------------- risici (Fase 6)


def can_work_in_unit(principal: Principal, unit_id: uuid.UUID) -> bool:
    """F6-01/F6-02 (IAM-007, DEL-004, 05 §3.3): tenantadmin eller aktivt medlem af enheden.

    Gælder fælles risikodata og livscyklus for ejerenheden samt vurderinger/kladder for
    vurderingsenheden. Kalderen skal desuden kunne se risikoen (ellers 404 tidligere i kæden).
    """
    return principal.is_tenant_admin or principal.unit_role(unit_id) is not None


def require_unit_work(principal: Principal, unit_id: uuid.UUID) -> None:
    if not can_work_in_unit(principal, unit_id):
        raise AccessDeniedError()
