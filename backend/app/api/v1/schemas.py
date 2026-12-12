"""Request-/response-DTO'er for Fase 3 (04 components.schemas). Eksterne felter er camelCase."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from pydantic.alias_generators import to_camel

Language = Literal["da", "en"]
TenantRoleOut = Literal["TENANT_ADMIN", "MEMBER"]


class _Out(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class UserSummaryOut(_Out):
    id: uuid.UUID
    display_name: str
    email: str | None = None
    is_active: bool


class TenantSummaryOut(_Out):
    id: uuid.UUID
    name: str
    tenant_role: TenantRoleOut
    preferred_language: Language


class MeContextOut(_Out):
    user: UserSummaryOut
    tenants: list[TenantSummaryOut]
    preferred_language: Language


class UserPreferencesUpdateIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    preferred_language: Language = Field(alias="preferredLanguage")


class BrandingOut(_Out):
    logo_url: str | None
    primary_color: str | None


class TenantOut(_Out):
    id: uuid.UUID
    name: str
    entra_tenant_id: str | None
    is_active: bool
    branding: BrandingOut
    created_at: datetime
    version: int


class BrandingIn(BaseModel):
    # Fravær og eksplicit null skelnes via `model_fields_set` (PATCH-semantik).
    model_config = ConfigDict(extra="ignore")

    logo_url: Annotated[str, StringConstraints(min_length=1, max_length=2048)] | None = Field(
        default=None, alias="logoUrl"
    )
    primary_color: Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")] | None = Field(
        default=None, alias="primaryColor"
    )


class TenantUpdateIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    # `name` er ikke nullable i 04: eksplicit null afvises af typen (422).
    name: Annotated[str, StringConstraints(min_length=1, max_length=200)] = Field(
        default=None, alias="name"  # type: ignore[assignment]
    )
    branding: BrandingIn | None = Field(default=None, alias="branding")
