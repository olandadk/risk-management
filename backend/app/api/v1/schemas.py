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


# --------------------------------------------------------------------------- Fase 4
# 04 TenantMember*, UnitRef, Program*, Project*, UnitMember*, PageMeta.

UnitTypeOut = Literal["PROGRAM", "PROJECT"]
UnitRoleOut = Literal["UNIT_ADMIN", "USER"]
UnitCode = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9][A-Z0-9_-]{1,19}$")]
UnitName = Annotated[str, StringConstraints(min_length=1, max_length=200)]
# 04 `format: email`: enkel strukturkontrol uden ekstern afhængighed; længde efter RFC 5321.
Email = Annotated[str, StringConstraints(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=320)]


class PageMetaOut(_Out):
    limit: int
    next_cursor: str | None
    has_more: bool


class TenantMemberOut(_Out):
    id: uuid.UUID
    user: UserSummaryOut
    role: TenantRoleOut
    is_active: bool
    created_at: datetime
    version: int


class TenantMemberListOut(_Out):
    items: list[TenantMemberOut]
    meta: PageMetaOut


class TenantMemberCreateIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    entra_object_id: uuid.UUID = Field(alias="entraObjectId")
    display_name: Annotated[str, StringConstraints(min_length=1)] = Field(alias="displayName")
    email: Email | None = Field(default=None, alias="email")
    role: TenantRoleOut = Field(alias="role")


class TenantMemberUpdateIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    # Ikke nullable i 04: eksplicit null afvises af typen (422).
    role: TenantRoleOut = Field(default=None, alias="role")  # type: ignore[arg-type]
    is_active: bool = Field(default=None, alias="isActive")  # type: ignore[assignment]


class UnitRefOut(_Out):
    id: uuid.UUID
    unit_type: UnitTypeOut
    code: str
    name: str


class ProgramOut(UnitRefOut):
    description: str | None
    is_active: bool
    created_at: datetime
    version: int


class ProjectOut(ProgramOut):
    program: UnitRefOut | None


class ProgramListOut(_Out):
    items: list[ProgramOut]
    meta: PageMetaOut


class ProjectListOut(_Out):
    items: list[ProjectOut]
    meta: PageMetaOut


class ProgramCreateIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    code: UnitCode = Field(alias="code")
    name: UnitName = Field(alias="name")
    description: str | None = Field(default=None, alias="description")
    administrator_user_id: uuid.UUID = Field(alias="administratorUserId")


class ProjectCreateIn(ProgramCreateIn):
    program_id: uuid.UUID | None = Field(default=None, alias="programId")


class ProgramUpdateIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    name: UnitName = Field(default=None, alias="name")  # type: ignore[assignment]
    description: str | None = Field(default=None, alias="description")
    is_active: bool = Field(default=None, alias="isActive")  # type: ignore[assignment]


class ProjectUpdateIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    # 04 ProjectUpdate.name har ingen længdegrænser; blank afvises i domænet (02 CHECK).
    name: str = Field(default=None, alias="name")  # type: ignore[assignment]
    description: str | None = Field(default=None, alias="description")
    program_id: uuid.UUID | None = Field(default=None, alias="programId")
    is_active: bool = Field(default=None, alias="isActive")  # type: ignore[assignment]


class UnitMemberOut(_Out):
    id: uuid.UUID
    user: UserSummaryOut
    role: UnitRoleOut
    is_active: bool
    version: int


class UnitMemberListOut(_Out):
    items: list[UnitMemberOut]
    meta: PageMetaOut


class UnitMemberCreateIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    user_id: uuid.UUID = Field(alias="userId")
    role: UnitRoleOut = Field(alias="role")


class UnitMemberUpdateIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    role: UnitRoleOut = Field(default=None, alias="role")  # type: ignore[arg-type]
    is_active: bool = Field(default=None, alias="isActive")  # type: ignore[assignment]
