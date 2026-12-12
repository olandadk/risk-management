"""Tenant, brugere, roller og organisatoriske enheder (02: »Tenant, users, roles …«).

Program og projekt er rækker i den fælles tabel `organizational_units` (CP-01).
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    ForeignKey,
    Index,
    PrimaryKeyConstraint,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db.base import Base
from app.infrastructure.db.enums import (
    PreferredLanguage,
    TenantRole,
    TenantStatus,
    UnitRole,
    UnitType,
    UserStatus,
    pg_enum,
)
from app.infrastructure.db.models._common import (
    UUID_TYPE,
    created_at,
    is_active,
    nn_text,
    nn_uuid,
    opt_text,
    opt_timestamp,
    opt_uuid,
    ref,
    row_version,
    tenant_fk,
    tenant_id_to_tenants,
    updated_at,
    uuid_pk,
)


class Tenant(Base):
    __tablename__ = "tenants"
    __table_args__ = (
        # SQL: `id uuid PRIMARY KEY` + `CONSTRAINT uq_tenant_id_pair UNIQUE (id)`. PostgreSQL
        # opretter kun én constraint (primærnøglen med navnet uq_tenant_id_pair), jf. F2-04.
        PrimaryKeyConstraint("id", name="uq_tenant_id_pair"),
        UniqueConstraint("code", name="uq_tenant_code"),
        Index(
            "uq_tenant_entra_directory",
            "entra_directory_id",
            unique=True,
            postgresql_where=text("entra_directory_id IS NOT NULL"),
        ),
    )

    row_version: Mapped[int] = row_version()
    id: Mapped[uuid.UUID] = mapped_column(UUID_TYPE, server_default=text("gen_random_uuid()"))
    code: Mapped[str] = nn_text()
    name: Mapped[str] = nn_text()
    status: Mapped[TenantStatus] = mapped_column(
        pg_enum("tenant_status"), nullable=False, server_default=text("'active'")
    )
    entra_directory_id: Mapped[uuid.UUID | None] = opt_uuid()
    entra_client_id: Mapped[uuid.UUID | None] = opt_uuid()
    uses_central_saas_app: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    onboarding_completed_at: Mapped[datetime | None] = opt_timestamp()
    template_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID_TYPE, ForeignKey(ref("product_template_versions", "id")), nullable=True
    )
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class TenantBranding(Base):
    __tablename__ = "tenant_branding"
    __table_args__ = (
        tenant_fk(
            "updated_by",
            "users",
            name="fk_branding_updated_by",
            deferrable=True,
            initially="DEFERRED",
        ),
    )

    row_version: Mapped[int] = row_version()
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID_TYPE, ForeignKey(ref("tenants", "id"), ondelete="CASCADE"), primary_key=True
    )
    logo_url: Mapped[str | None] = opt_text()
    primary_color: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'#1F4E78'::text")
    )
    updated_at: Mapped[datetime] = updated_at()
    updated_by: Mapped[uuid.UUID | None] = opt_uuid()


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_users_tenant_id"),
        UniqueConstraint(
            "tenant_id", "entra_tenant_id", "entra_object_id", name="uq_users_entra_identity"
        ),
        {
            "comment": "One tenant-scoped profile per person per tenant; "
            "no cross-tenant profile sharing."
        },
    )

    row_version: Mapped[int] = row_version()
    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_id_to_tenants("RESTRICT")
    entra_tenant_id: Mapped[uuid.UUID] = nn_uuid()
    entra_object_id: Mapped[uuid.UUID] = nn_uuid()
    user_principal_name: Mapped[str | None] = opt_text()
    email: Mapped[str | None] = opt_text()
    display_name: Mapped[str] = nn_text()
    preferred_language: Mapped[PreferredLanguage] = mapped_column(
        pg_enum("preferred_language"), nullable=False, server_default=text("'da'")
    )
    status: Mapped[UserStatus] = mapped_column(
        pg_enum("user_status"), nullable=False, server_default=text("'active'")
    )
    deactivated_at: Mapped[datetime | None] = opt_timestamp()
    anonymized_at: Mapped[datetime | None] = opt_timestamp()
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class TenantUserRole(Base):
    __tablename__ = "tenant_user_roles"
    __table_args__ = (
        PrimaryKeyConstraint("tenant_id", "user_id", "role"),
        tenant_fk("user_id", "users", ondelete="CASCADE"),
        tenant_fk("granted_by", "users", deferrable=True, initially="DEFERRED"),
    )

    row_version: Mapped[int] = row_version()
    tenant_id: Mapped[uuid.UUID] = tenant_id_to_tenants("CASCADE")
    user_id: Mapped[uuid.UUID] = nn_uuid()
    role: Mapped[TenantRole] = mapped_column(pg_enum("tenant_role"), nullable=False)
    granted_at: Mapped[datetime] = created_at()
    granted_by: Mapped[uuid.UUID | None] = opt_uuid()


class OrganizationalUnit(Base):
    __tablename__ = "organizational_units"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_unit_tenant_id"),
        UniqueConstraint("tenant_id", "code", name="uq_unit_code"),
        tenant_fk(
            "parent_program_id", "organizational_units", deferrable=True, initially="DEFERRED"
        ),
        tenant_fk("primary_admin_user_id", "users"),
        tenant_fk("created_by", "users"),
        tenant_fk("updated_by", "users"),
        Index("ix_units_tenant_type_active", "tenant_id", "unit_type", "is_active"),
        Index(
            "ix_units_parent_program",
            "tenant_id",
            "parent_program_id",
            postgresql_where=text("parent_program_id IS NOT NULL"),
        ),
    )

    description: Mapped[str | None] = opt_text()
    row_version: Mapped[int] = row_version()
    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_id_to_tenants("RESTRICT")
    unit_type: Mapped[UnitType] = mapped_column(pg_enum("unit_type"), nullable=False)
    parent_program_id: Mapped[uuid.UUID | None] = opt_uuid()
    code: Mapped[str] = nn_text()
    name: Mapped[str] = nn_text()
    primary_admin_user_id: Mapped[uuid.UUID] = nn_uuid()
    is_active: Mapped[bool] = is_active()
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID] = nn_uuid()
    updated_at: Mapped[datetime] = updated_at()
    updated_by: Mapped[uuid.UUID] = nn_uuid()


class UnitMembership(Base):
    __tablename__ = "unit_memberships"
    __table_args__ = (
        PrimaryKeyConstraint("tenant_id", "unit_id", "user_id"),
        tenant_fk("unit_id", "organizational_units", ondelete="CASCADE"),
        tenant_fk("user_id", "users", ondelete="CASCADE"),
        tenant_fk("granted_by", "users"),
        Index("ix_unit_memberships_user", "tenant_id", "user_id", "unit_id"),
    )

    is_active: Mapped[bool] = is_active()
    row_version: Mapped[int] = row_version()
    tenant_id: Mapped[uuid.UUID] = tenant_id_to_tenants("CASCADE")
    unit_id: Mapped[uuid.UUID] = nn_uuid()
    user_id: Mapped[uuid.UUID] = nn_uuid()
    role: Mapped[UnitRole] = mapped_column(pg_enum("unit_role"), nullable=False)
    granted_at: Mapped[datetime] = created_at()
    granted_by: Mapped[uuid.UUID] = nn_uuid()
