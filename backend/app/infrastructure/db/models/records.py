"""Opfølgningslog og eksterne dokumentlinks (02: »Follow-up log, external documents …«).

Dokumenter lagres ikke; kun HTTPS-links (CHECK i SQL). Opfølgningsposter er append-only.
"""

import uuid
from datetime import datetime

from sqlalchemy import Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db.base import Base
from app.infrastructure.db.enums import FollowUpType, pg_enum
from app.infrastructure.db.models._common import (
    created_at,
    nn_text,
    nn_uuid,
    opt_text,
    row_version,
    tenant_fk,
    tenant_id_plain,
    uuid_pk,
)


class FollowUpEntry(Base):
    __tablename__ = "follow_up_entries"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_follow_up_tenant_id"),
        tenant_fk("risk_id", "risks"),
        tenant_fk("created_by", "users"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_id_plain()
    risk_id: Mapped[uuid.UUID] = nn_uuid()
    entry_type: Mapped[FollowUpType] = mapped_column(pg_enum("follow_up_type"), nullable=False)
    body: Mapped[str] = nn_text()
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID] = nn_uuid()


Index(
    "ix_follow_up_risk_date",
    FollowUpEntry.tenant_id,
    FollowUpEntry.risk_id,
    FollowUpEntry.created_at.desc(),
)


class DocumentLink(Base):
    __tablename__ = "document_links"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_document_link_tenant_id"),
        tenant_fk("risk_id", "risks"),
        tenant_fk("created_by", "users"),
        Index("ix_document_links_risk", "tenant_id", "risk_id", "created_at"),
    )

    row_version: Mapped[int] = row_version()
    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_id_plain()
    risk_id: Mapped[uuid.UUID] = nn_uuid()
    title: Mapped[str] = nn_text()
    url: Mapped[str] = nn_text()
    document_type: Mapped[str | None] = opt_text()
    created_at: Mapped[datetime] = created_at()
    created_by: Mapped[uuid.UUID] = nn_uuid()
