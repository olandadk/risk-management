"""Identity (04: GET /me = getMe, PATCH /me/preferences = updateMyPreferences). Tenantless."""

from fastapi import APIRouter

from app.api.auth import IdentityDep
from app.api.dependencies import IdentityServiceDep
from app.api.v1.schemas import (
    MeContextOut,
    TenantSummaryOut,
    UserPreferencesUpdateIn,
    UserSummaryOut,
)
from app.application.identity import MeView
from app.infrastructure.db.enums import PreferredLanguage

router = APIRouter(tags=["Identity"])


def _to_out(view: MeView) -> MeContextOut:
    return MeContextOut(
        user=UserSummaryOut(
            id=view.user.id,
            display_name=view.user.display_name,
            email=view.user.email,
            # Resolveren returnerer kun aktive profiler.
            is_active=True,
        ),
        tenants=[
            TenantSummaryOut(
                id=t.id,
                name=t.name,
                tenant_role=t.tenant_role.value,
                preferred_language=t.preferred_language.value,
            )
            for t in view.tenants
        ],
        preferred_language=view.preferred_language.value,
    )


@router.get("/me", operation_id="getMe", response_model=MeContextOut)
async def get_me(identity: IdentityDep, service: IdentityServiceDep) -> MeContextOut:
    return _to_out(await service.get_me(identity))


@router.patch("/me/preferences", operation_id="updateMyPreferences", response_model=MeContextOut)
async def update_my_preferences(
    body: UserPreferencesUpdateIn, identity: IdentityDep, service: IdentityServiceDep
) -> MeContextOut:
    view = await service.update_my_preferences(identity, PreferredLanguage(body.preferred_language))
    return _to_out(view)
