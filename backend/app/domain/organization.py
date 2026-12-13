"""Rene organisationsregler for Fase 4 (tenantmedlemmer, enheder, enhedsmedlemskaber).

Reglerne har ingen I/O. Application-laget henter de nødvendige fakta i samme transaktion og
lader denne modul afgøre, om ændringen er tilladt.
"""

import uuid
from collections.abc import Collection
from dataclasses import dataclass

from app.domain.errors import ConflictError, RequestValidationFailedError
from app.domain.policy import TenantRoleName, UnitRoleName


class LastTenantAdminError(ConflictError):
    """CR-2026-12-12-fase4-organization pkt. 4 (F4-07)."""

    default_message = "The tenant must keep at least one active tenant administrator"


class PrimaryUnitAdminError(ConflictError):
    """F4-07 / 02 validate_unit_primary_admin: primær administrator skal forblive UNIT_ADMIN."""

    default_message = "The unit's primary administrator must remain an active unit administrator"


class AnonymizedProfileError(ConflictError):
    """En anonymiseret profil kan ikke genaktiveres eller ændres (IAM-014, 02 ck_user_lifecycle)."""

    default_message = "An anonymized profile cannot be changed"


class AlreadyMemberError(ConflictError):
    """Medlemskabet/profilen findes allerede (F4-10)."""

    default_message = "The member already exists"


class UnitCodeTakenError(ConflictError):
    """Enhedskoden er allerede brugt i tenanten (ORG-013, 02 uq_unit_code)."""

    default_message = "The unit code is already in use in this tenant"


# F12-02 (produktejer 2026-12-13): fast label + kort reference til den anonyme `users.id`, så
# flere anonymiserede brugere kan skelnes i historikken uden personoplysninger (IAM-014).
ANONYMIZED_DISPLAY_NAME_PREFIX = "Anonymiseret bruger"


def anonymized_display_name(user_id: uuid.UUID) -> str:
    return f"{ANONYMIZED_DISPLAY_NAME_PREFIX} {user_id.hex[:8]}"


@dataclass(frozen=True, slots=True)
class MemberState:
    role: TenantRoleName
    is_active: bool


def ensure_tenant_keeps_admin(
    active_admin_ids: Collection[uuid.UUID],
    target_user_id: uuid.UUID,
    after: MemberState,
) -> None:
    """Afvis en ændring, der efterlader tenanten uden aktiv TENANT_ADMIN (F4-07)."""
    remains_admin = after.is_active and after.role is TenantRoleName.TENANT_ADMIN
    if remains_admin or target_user_id not in active_admin_ids:
        return
    if not set(active_admin_ids) - {target_user_id}:
        raise LastTenantAdminError()


def ensure_primary_admin_kept(
    primary_admin_user_id: uuid.UUID,
    target_user_id: uuid.UUID,
    *,
    role_after: UnitRoleName,
    is_active_after: bool,
) -> None:
    """Primær administrator må ikke nedgraderes eller miste medlemskabet (F4-07)."""
    if target_user_id != primary_admin_user_id:
        return
    if role_after is not UnitRoleName.UNIT_ADMIN or not is_active_after:
        raise PrimaryUnitAdminError()


def require_non_blank(value: str | None, path: str) -> str:
    """02 `CHECK (btrim(x) <> '')` → 422 med feltreference i stedet for databasefejl."""
    if value is None or not value.strip():
        raise RequestValidationFailedError(path, "Value must not be blank")
    return value
