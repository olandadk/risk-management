"""Tenant-transaktion: `SET LOCAL app.tenant_id` kun inde i en eksplicit transaktion.

`set_config('app.tenant_id', :tenant_id, true)` er semantisk identisk med
`SET LOCAL app.tenant_id = …`, men tager værdien som bundet parameter (ingen SQL-sammensætning).
Værdien forsvinder ved COMMIT/ROLLBACK, så en pooled forbindelse aldrig genbruger en anden
tenants kontekst. RLS-policies i 02 fejler lukket, når konteksten mangler.
"""

import logging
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
async def tenant_transaction(
    session_factory: async_sessionmaker[AsyncSession], scope: TenantScope
) -> AsyncIterator[TenantSession]:
    """Åbn én transaktion med tenantkontekst; commit ved succes, rollback ved fejl.

    Kendte databasefejl (også dem fra deferred triggers ved COMMIT) oversættes til
    domænefejl uden SQL-detaljer.
    """
    if not isinstance(scope, TenantScope):
        raise TypeError("scope skal være et TenantScope")
    try:
        async with session_factory() as session, session.begin():
            await session.execute(_SET_TENANT, {"tenant_id": str(scope.tenant_id)})
            yield TenantSession(session=session, scope=scope)
    except DBAPIError as exc:
        translated = translate_db_error(exc)
        if translated is None:
            raise
        logger.info(
            "database rejected tenant transaction",
            extra={"fields": {"sqlstate": sqlstate_of(exc), "error": type(translated).__name__}},
        )
        raise translated from None
