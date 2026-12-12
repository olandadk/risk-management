"""Readiness use case (getReadiness)."""

import logging
from collections.abc import Awaitable, Callable

logger = logging.getLogger(__name__)

DatabasePing = Callable[[], Awaitable[None]]


class ReadinessService:
    def __init__(self, database_ping: DatabasePing | None) -> None:
        self._database_ping = database_ping

    async def is_ready(self) -> bool:
        if self._database_ping is None:
            logger.warning("readiness: database not configured")
            return False
        try:
            await self._database_ping()
        except Exception as exc:
            # Kun fejltypen logges – beskeden kan indeholde forbindelsesdetaljer.
            logger.warning(
                "readiness: database unavailable",
                extra={"fields": {"errorType": type(exc).__name__}},
            )
            return False
        return True
