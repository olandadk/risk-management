"""Matrixkonfigurationer og uforanderlige publicerede versioner (02: »Matrix configurations …«).

Farvezonen ligger kun i `matrix_cells` – aldrig som scoreintervaller i kode.

F2-05 er løst ved CR-2026-12-12-fase2-matrix-trigger (Alembic-revision 0003).
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    FetchedValue,
    ForeignKeyConstraint,
    Index,
    Integer,
    PrimaryKeyConstraint,
    SmallInteger,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db.base import Base
from app.infrastructure.db.enums import (
    MatrixDimension,
    MatrixVersionStatus,
    RiskZone,
    pg_enum,
)
from app.infrastructure.db.models._common import (
    TIMESTAMPTZ,
    created_at,
    is_active,
    nn_text,
    nn_uuid,
    opt_text,
    opt_uuid,
    ref,
    row_version,
    tenant_fk,
    tenant_id_plain,
    tenant_id_to_tenants,
    updated_at,
    uuid_pk,
)


def _matrix_version_fk() -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["tenant_id", "matrix_version_id"],
        [ref("matrix_versions", "tenant_id"), ref("matrix_versions", "id")],
        ondelete="CASCADE",
    )


class MatrixConfiguration(Base):
    __tablename__ = "matrix_configurations"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_matrix_config_tenant_id"),
        tenant_fk("unit_id", "organizational_units"),
        tenant_fk("created_by", "users"),
        tenant_fk("updated_by", "users"),
        Index(
            "uq_active_tenant_matrix_configuration",
            "tenant_id",
            unique=True,
            postgresql_where=text("unit_id IS NULL AND is_active"),
        ),
        Index(
            "uq_active_unit_matrix_configuration",
            "tenant_id",
            "unit_id",
            unique=True,
            postgresql_where=text("unit_id IS NOT NULL AND is_active"),
        ),
    )

    row_version: Mapped[int] = row_version()
    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_id_to_tenants("RESTRICT")
    unit_id: Mapped[uuid.UUID | None] = opt_uuid()
    name: Mapped[str] = nn_text()
    is_active: Mapped[bool] = is_active()
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID] = nn_uuid()
    updated_at: Mapped[datetime] = updated_at()
    updated_by: Mapped[uuid.UUID] = nn_uuid()


class MatrixVersion(Base):
    __tablename__ = "matrix_versions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_matrix_version_tenant_id"),
        UniqueConstraint(
            "tenant_id", "configuration_id", "version_no", name="uq_matrix_version_no"
        ),
        tenant_fk("configuration_id", "matrix_configurations"),
        tenant_fk("created_by", "users"),
        tenant_fk("published_by", "users"),
    )

    row_version: Mapped[int] = row_version()
    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_id_to_tenants("RESTRICT")
    configuration_id: Mapped[uuid.UUID] = nn_uuid()
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[MatrixVersionStatus] = mapped_column(
        pg_enum("matrix_version_status"), nullable=False, server_default=text("'draft'")
    )
    change_note: Mapped[str | None] = opt_text()
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID] = nn_uuid()
    # validate_matrix_version_change() sætter published_at ved publicering.
    published_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMPTZ, nullable=True, server_onupdate=FetchedValue()
    )
    published_by: Mapped[uuid.UUID | None] = opt_uuid()


Index(
    "ix_matrix_versions_current",
    MatrixVersion.tenant_id,
    MatrixVersion.configuration_id,
    MatrixVersion.version_no.desc(),
    postgresql_where=text("status = 'published'::risk_management.matrix_version_status"),
)


class MatrixLevelLabel(Base):
    __tablename__ = "matrix_level_labels"
    __table_args__ = (
        PrimaryKeyConstraint("tenant_id", "matrix_version_id", "dimension", "level"),
        _matrix_version_fk(),
    )

    tenant_id: Mapped[uuid.UUID] = tenant_id_plain()
    matrix_version_id: Mapped[uuid.UUID] = nn_uuid()
    dimension: Mapped[MatrixDimension] = mapped_column(pg_enum("matrix_dimension"), nullable=False)
    level: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    label_da: Mapped[str] = nn_text()
    label_en: Mapped[str] = nn_text()
    description_da: Mapped[str | None] = opt_text()
    description_en: Mapped[str | None] = opt_text()


class MatrixCell(Base):
    __tablename__ = "matrix_cells"
    __table_args__ = (
        PrimaryKeyConstraint("tenant_id", "matrix_version_id", "probability", "impact"),
        _matrix_version_fk(),
    )

    tenant_id: Mapped[uuid.UUID] = tenant_id_plain()
    matrix_version_id: Mapped[uuid.UUID] = nn_uuid()
    probability: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    impact: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    zone: Mapped[RiskZone] = mapped_column(pg_enum("risk_zone"), nullable=False)
