"""Databaseforbindelse. Tenantkontekst (`SET LOCAL app.tenant_id`) indføres i Fase 2."""

import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine


def create_engine(url: str) -> AsyncEngine:
    return create_async_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5)


async def ping(engine: AsyncEngine, timeout_seconds: float) -> None:
    """Kør `SELECT 1`. Rejser ved fejl eller timeout."""
    async with asyncio.timeout(timeout_seconds), engine.connect() as connection:
        await connection.execute(text("SELECT 1"))
