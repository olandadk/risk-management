"""Alembic-miljø (async, psycopg 3).

Migrationer køres med en migrationsrolle via RISK_MIGRATION_DATABASE_URL – ikke med
runtime-rollen `risk_app` (02b). Revisionerne kører de frosne SQL-kontraktkopier; ORM-
metadata bruges kun til sammenligning (tests/integration/test_orm_matches_schema.py).

`alembic_version` ligger fast i `public`, så den ikke afhænger af search_path (F2-01).
"""

import asyncio
import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from app.infrastructure.db.models import Base

config = context.config
if config.config_file_name is not None:
    # Alembic må ikke deaktivere appens loggere, når den kører in-process (fx i tests).
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata
VERSION_TABLE_SCHEMA = "public"


def _database_url() -> str:
    url = os.environ.get("RISK_MIGRATION_DATABASE_URL")
    if not url:
        raise RuntimeError("RISK_MIGRATION_DATABASE_URL er ikke sat")
    return url


def run_migrations_offline() -> None:
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        version_table_schema=VERSION_TABLE_SCHEMA,
    )
    with context.begin_transaction():
        context.run_migrations()


def _run(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        version_table_schema=VERSION_TABLE_SCHEMA,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    engine = create_async_engine(_database_url())
    async with engine.connect() as connection:
        await connection.run_sync(_run)
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
