"""Synkron Excel-import: batches, staging-rækker, fund og katalogbeslutninger.

02: »imports« og »import_staging_rows«. Ingen jobtabeller eller kø (SYNC-002).
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Computed,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db.base import Base
from app.infrastructure.db.enums import (
    ImportCatalogDecision,
    ImportCatalogType,
    ImportIssueSeverity,
    ImportStatus,
    pg_enum,
)
from app.infrastructure.db.models._common import (
    TIMESTAMPTZ,
    created_at,
    nn_text,
    nn_uuid,
    opt_text,
    opt_timestamp,
    opt_uuid,
    row_version,
    tenant_fk,
    tenant_id_plain,
    uuid_pk,
)


def _counter() -> Mapped[int]:
    return mapped_column(Integer, nullable=False, server_default=text("0"))


class ImportBatch(Base):
    __tablename__ = "import_batches"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_import_batch_tenant_id"),
        tenant_fk("unit_id", "organizational_units"),
        tenant_fk("created_by", "users"),
    )

    expires_at: Mapped[datetime] = mapped_column(
        TIMESTAMPTZ, nullable=False, server_default=text("(now() + '24:00:00'::interval)")
    )
    row_version: Mapped[int] = row_version()
    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_id_plain()
    unit_id: Mapped[uuid.UUID] = nn_uuid()
    filename: Mapped[str] = nn_text()
    content_sha256: Mapped[str] = nn_text()
    status: Mapped[ImportStatus] = mapped_column(
        pg_enum("import_status"), nullable=False, server_default=text("'uploaded'")
    )
    risk_count: Mapped[int] = _counter()
    action_count: Mapped[int] = _counter()
    draft_count: Mapped[int] = _counter()
    warning_count: Mapped[int] = _counter()
    error_count: Mapped[int] = _counter()
    confirmed_at: Mapped[datetime | None] = opt_timestamp()
    completed_at: Mapped[datetime | None] = opt_timestamp()
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID] = nn_uuid()


Index(
    "ix_import_duplicate_detection",
    ImportBatch.tenant_id,
    ImportBatch.unit_id,
    func.lower(ImportBatch.content_sha256),
    ImportBatch.created_at.desc(),
)


class ImportStagingRow(Base):
    __tablename__ = "import_staging_rows"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_import_staging_tenant_id"),
        UniqueConstraint(
            "tenant_id", "import_batch_id", "sheet_type", "row_number", name="uq_import_staging_row"
        ),
        tenant_fk("import_batch_id", "import_batches", ondelete="CASCADE"),
        Index("ix_import_staging_batch", "tenant_id", "import_batch_id", "sheet_type"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_id_plain()
    import_batch_id: Mapped[uuid.UUID] = nn_uuid()
    sheet_type: Mapped[str] = nn_text()
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    import_reference: Mapped[str | None] = opt_text()
    normalized_data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    row_version: Mapped[int] = row_version()
    created_at: Mapped[datetime] = created_at()


class ImportIssue(Base):
    __tablename__ = "import_issues"
    __table_args__ = (tenant_fk("import_batch_id", "import_batches", ondelete="CASCADE"),)

    row_version: Mapped[int] = row_version()
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tenant_id: Mapped[uuid.UUID] = tenant_id_plain()
    import_batch_id: Mapped[uuid.UUID] = nn_uuid()
    severity: Mapped[ImportIssueSeverity] = mapped_column(
        pg_enum("import_issue_severity"), nullable=False
    )
    sheet_name: Mapped[str | None] = opt_text()
    row_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    column_name: Mapped[str | None] = opt_text()
    issue_code: Mapped[str] = nn_text()
    message: Mapped[str] = nn_text()


class ImportCatalogResolution(Base):
    __tablename__ = "import_catalog_resolutions"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "import_batch_id",
            "catalog_type",
            "normalized_value",
            name="uq_import_catalog_value",
        ),
        tenant_fk("import_batch_id", "import_batches", ondelete="CASCADE"),
        tenant_fk("matched_objective_id", "risk_objectives"),
        tenant_fk("matched_category_id", "risk_categories"),
        tenant_fk("resolved_by", "users"),
    )

    row_version: Mapped[int] = row_version()
    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_id_plain()
    import_batch_id: Mapped[uuid.UUID] = nn_uuid()
    catalog_type: Mapped[ImportCatalogType] = mapped_column(
        pg_enum("import_catalog_type"), nullable=False
    )
    source_value: Mapped[str] = nn_text()
    normalized_value: Mapped[str] = mapped_column(
        Text, Computed("lower(btrim(source_value))", persisted=True)
    )
    decision: Mapped[ImportCatalogDecision] = mapped_column(
        pg_enum("import_catalog_decision"), nullable=False
    )
    matched_objective_id: Mapped[uuid.UUID | None] = opt_uuid()
    matched_category_id: Mapped[uuid.UUID | None] = opt_uuid()
    created_local_id: Mapped[uuid.UUID | None] = opt_uuid()
    resolved_at: Mapped[datetime] = created_at()
    resolved_by: Mapped[uuid.UUID] = nn_uuid()
