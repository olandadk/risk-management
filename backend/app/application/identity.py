"""getMe og updateMyPreferences (CR-2026-12-12-fase3-identity, F3-01–F3-03, F3-05).

Bruger udelukkende resolver-engine (`risk_identity_resolver`, 03 pkt. 2). Den primære profil er
den første efter `tenant_name ASC, user_id ASC` (F3-02); den leverer `user` og top-level
`preferredLanguage`. Uden aktiv profil kastes `NoActiveProfileError` (403, F3-03).
"""

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncEngine

from app.domain.errors import NoActiveProfileError
from app.domain.identity import EntraIdentity
from app.domain.policy import TenantRoleName
from app.infrastructure.db.enums import PreferredLanguage
from app.infrastructure.db.identity import (
    IdentityTenant,
    resolve_identity_tenants,
    update_identity_preferred_language,
)


@dataclass(frozen=True, slots=True)
class MeUser:
    id: uuid.UUID
    display_name: str
    email: str | None


@dataclass(frozen=True, slots=True)
class MeTenant:
    id: uuid.UUID
    name: str
    tenant_role: TenantRoleName
    preferred_language: PreferredLanguage


@dataclass(frozen=True, slots=True)
class MeView:
    user: MeUser
    tenants: list[MeTenant]
    preferred_language: PreferredLanguage


def build_me(profiles: list[IdentityTenant]) -> MeView:
    if not profiles:
        raise NoActiveProfileError()
    ordered = sorted(profiles, key=lambda p: (p.tenant_name, str(p.user_id)))
    primary = ordered[0]
    return MeView(
        user=MeUser(id=primary.user_id, display_name=primary.display_name, email=primary.email),
        tenants=[
            MeTenant(
                id=p.tenant_id,
                name=p.tenant_name,
                tenant_role=(
                    TenantRoleName.TENANT_ADMIN if p.is_company_admin else TenantRoleName.MEMBER
                ),
                preferred_language=p.preferred_language,
            )
            for p in ordered
        ],
        preferred_language=primary.preferred_language,
    )


class IdentityService:
    def __init__(self, resolver_engine: AsyncEngine | None) -> None:
        self._engine = resolver_engine

    def _require_engine(self) -> AsyncEngine:
        if self._engine is None:
            raise RuntimeError("Identity-resolver-databasen er ikke konfigureret")
        return self._engine

    async def get_me(self, identity: EntraIdentity) -> MeView:
        return build_me(await resolve_identity_tenants(self._require_engine(), identity))

    async def update_my_preferences(
        self, identity: EntraIdentity, language: PreferredLanguage
    ) -> MeView:
        profiles = await update_identity_preferred_language(
            self._require_engine(), identity, language
        )
        # Uden aktiv profil: 403 NO_ACTIVE_PROFILE som getMe (F3-05, deklareret i 04).
        return build_me(profiles)
