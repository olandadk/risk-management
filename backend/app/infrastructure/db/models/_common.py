"""Fælles kolonne- og constraint-hjælpere for modellerne.

Tenant-relationer modelleres udelukkende som sammensatte fremmednøgler
`(tenant_id, <kolonne>) → <tabel>(tenant_id, id)` præcis som i SQL-kontrakten.
Der defineres bevidst ingen `relationship()`; joins skrives eksplicit med `tenant_id`.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    FetchedValue,
    ForeignKey,
    ForeignKeyConstraint,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db.base import SCHEMA

UUID_TYPE = UUID(as_uuid=True)
TIMESTAMPTZ = DateTime(timezone=True)


def ref(table: str, column: str) -> str:
    return f"{SCHEMA}.{table}.{column}"


def tenant_fk(
    column: str,
    table: str,
    *,
    target: str = "id",
    name: str | None = None,
    **options: Any,
) -> ForeignKeyConstraint:
    """`FOREIGN KEY (tenant_id, column) REFERENCES table(tenant_id, target)`."""
    return ForeignKeyConstraint(
        ["tenant_id", column],
        [ref(table, "tenant_id"), ref(table, target)],
        name=name,
        **options,
    )


def uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID_TYPE, primary_key=True, server_default=text("gen_random_uuid()"))


def tenant_id_to_tenants(ondelete: str) -> Mapped[uuid.UUID]:
    """`tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE <ondelete>`."""
    return mapped_column(
        UUID_TYPE, ForeignKey(ref("tenants", "id"), ondelete=ondelete), nullable=False
    )


def tenant_id_plain() -> Mapped[uuid.UUID]:
    """`tenant_id uuid NOT NULL` uden direkte FK til tenants (sammensatte FK'er dækker)."""
    return mapped_column(UUID_TYPE, nullable=False)


def row_version() -> Mapped[int]:
    """`row_version bigint NOT NULL DEFAULT 1`; øges af `bump_row_version()`-triggeren."""
    return mapped_column(
        BigInteger, nullable=False, server_default=text("1"), server_onupdate=FetchedValue()
    )


def created_at() -> Mapped[datetime]:
    return mapped_column(TIMESTAMPTZ, nullable=False, server_default=text("now()"))


def updated_at() -> Mapped[datetime]:
    """Sættes af `set_updated_at()`-triggeren ved UPDATE."""
    return mapped_column(
        TIMESTAMPTZ,
        nullable=False,
        server_default=text("now()"),
        server_onupdate=FetchedValue(),
    )


def nn_text() -> Mapped[str]:
    return mapped_column(Text, nullable=False)


def opt_text() -> Mapped[str | None]:
    return mapped_column(Text, nullable=True)


def nn_uuid() -> Mapped[uuid.UUID]:
    return mapped_column(UUID_TYPE, nullable=False)


def opt_uuid() -> Mapped[uuid.UUID | None]:
    return mapped_column(UUID_TYPE, nullable=True)


def opt_timestamp() -> Mapped[datetime | None]:
    return mapped_column(TIMESTAMPTZ, nullable=True)


def is_active(default: bool = True) -> Mapped[bool]:
    return mapped_column(
        Boolean, nullable=False, server_default=text("true" if default else "false")
    )
