"""Tenant-transaktion: `SET LOCAL app.tenant_id` kun inde i en eksplicit transaktion.

`set_config('app.tenant_id', :tenant_id, true)` er semantisk identisk med
`SET LOCAL app.tenant_id = …`, men tager værdien som bundet parameter (ingen SQL-sammensætning).
Værdien forsvinder ved COMMIT/ROLLBACK, så en pooled forbindelse aldrig genbruger en anden
tenants kontekst. RLS-policies i 02 fejler lukket, når konteksten mangler.
"""

import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.tenant_scope import TenantScope
from app.infrastructure.db.errors import sqlstate_of, translate_db_error

logger = logging.getLogger(__name__)

_SET_TENANT = text("SELECT set_config('app.tenant_id', :tenant_id, true)")


@dataclass(frozen=True, slots=True)
class TenantSession:
    """En åben, tenant-afgrænset transaktion. Eneste indgang for repositories."""

    session: AsyncSession
    scope: TenantScope


@asynccontextmanager
async def _translated_errors() -> AsyncIterator[None]:
    try:
        yield
    except DBAPIError as exc:
        translated = translate_db_error(exc)
        if translated is None:
            raise
        logger.info(
            "database rejected tenant transaction",
            extra={"fields": {"sqlstate": sqlstate_of(exc), "error": type(translated).__name__}},
        )
        raise translated from None


@asynccontextmanager
async def selected_tenant_transaction(
    session_factory: async_sessionmaker[AsyncSession],
    selected_tenant_id: uuid.UUID,
    *,
    isolation_level: str | None = None,
) -> AsyncIterator[AsyncSession]:
    """Transaktion med tenantkontekst for en *klientvalgt, endnu ikke valideret* tenant.

    Bruges kun af application-laget til at validere medlemskab (06 §3.2): RLS begrænser alle
    opslag til den valgte tenant, og kalderen må først konstruere et `TenantScope`/
    `TenantSession` efter, at en aktiv profil for den verificerede identitet er fundet – i samme
    transaktion, så et fjernet medlemskab afskærer adgang med det samme.
    """
    if not isinstance(selected_tenant_id, uuid.UUID):
        raise TypeError("selected_tenant_id skal være en uuid.UUID")
    async with _translated_errors(), session_factory() as session, session.begin():
        if isolation_level is not None:
            # Skal ske, før første forespørgsel tager et snapshot (fx REPEATABLE READ til et
            # konsistent rapportsnapshot, F10-05). SQLAlchemy nulstiller niveauet ved retur.
            await session.connection(execution_options={"isolation_level": isolation_level})
        await session.execute(_SET_TENANT, {"tenant_id": str(selected_tenant_id)})
        yield session


@asynccontextmanager
async def tenant_transaction(
    session_factory: async_sessionmaker[AsyncSession], scope: TenantScope
) -> AsyncIterator[TenantSession]:
    """Åbn én transaktion med tenantkontekst; commit ved succes, rollback ved fejl.

    Kendte databasefejl (også dem fra deferred triggers ved COMMIT) oversættes til
    domænefejl uden SQL-detaljer.
    """
    if not isinstance(scope, TenantScope):
        raise TypeError("scope skal være et TenantScope")
    async with _translated_errors(), session_factory() as session, session.begin():
        await session.execute(_SET_TENANT, {"tenant_id": str(scope.tenant_id)})
        yield TenantSession(session=session, scope=scope)
