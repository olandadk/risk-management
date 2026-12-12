"""Deklarativ basis for SQLAlchemy-modellerne.

Modellerne spejler `docs/02-database-schema.sql`. Selve DDL'en (inkl. CHECK-constraints,
triggers, views og RLS) ejes af Alembic-baselinen, som kører SQL-kontrakten uændret.
"""

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

SCHEMA = "risk_management"


class Base(DeclarativeBase):
    metadata = MetaData(schema=SCHEMA)
    # Trigger-/server-satte kolonner (business_id, version_no, zone, row_version, updated_at,
    # genererede kolonner) hentes med RETURNING ved INSERT/UPDATE – ingen async lazy-load.
    __mapper_args__ = {"eager_defaults": True}  # noqa: RUF012
