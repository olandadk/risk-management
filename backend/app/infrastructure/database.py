"""Databaseforbindelse, engine- og session-factory.

Alle forbindelser sætter `search_path=risk_management,public`, fordi triggerfunktionerne i
`02-database-schema.sql` bruger ukvalificerede tabelnavne (F2-01). Tenantkontekst sættes
kun transaktionslokalt via `app.infrastructure.db.tenant_session.tenant_transaction`.
"""

import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.infrastructure.db.base import SCHEMA

SEARCH_PATH = f"{SCHEMA},public"


def create_engine(url: str, *, pool_size: int = 5, max_overflow: int = 5) -> AsyncEngine:
    return create_async_engine(
        url,
        pool_pre_ping=True,
        pool_size=pool_size,
        max_overflow=max_overflow,
        connect_args={"options": f"-c search_path={SEARCH_PATH}"},
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    # autoflush=False: skrivninger sendes eksplicit (flush/commit) inden for tenant-transaktionen.
    return async_sessionmaker(engine, expire_on_commit=False, autoflush=False)


async def ping(engine: AsyncEngine, timeout_seconds: float) -> None:
    """Kør `SELECT 1`. Rejser ved fejl eller timeout."""
    async with asyncio.timeout(timeout_seconds), engine.connect() as connection:
        await connection.execute(text("SELECT 1"))
