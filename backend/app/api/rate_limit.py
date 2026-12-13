"""FastAPI-dependencies for rate limit på de operationer, der deklarerer `429` (04; F12-05).

Nøglen er den validerede Entra-identitet (`tid`, `oid`) og evalueres efter tokenvalidering,
men før tenanttransaktionen. Afvisning giver `429` som Problem med `Retry-After`.
"""

import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request

from app.api.auth import IdentityDep
from app.api.problem import ProblemError
from app.core.rate_limit import ConcurrencyLimiter, SlidingWindowLimiter
from app.domain.identity import EntraIdentity

logger = logging.getLogger(__name__)

# Rapportgenerering kan køre op til `report_render_timeout_seconds`.
REPORT_BUSY_RETRY_AFTER_SECONDS = 5


@dataclass(frozen=True, slots=True)
class RateLimits:
    imports: SlidingWindowLimiter
    reports: SlidingWindowLimiter
    report_concurrency: ConcurrencyLimiter


def _limits(request: Request) -> RateLimits:
    limits: RateLimits = request.app.state.rate_limits
    return limits


def _rejected(group: str, retry_after: int) -> ProblemError:
    # Kun gruppen logges; ingen identitet, token eller tenant.
    logger.info("rate limited", extra={"fields": {"group": group}})
    return ProblemError(429, detail="Too many requests", headers={"Retry-After": str(retry_after)})


def _key(identity: EntraIdentity) -> tuple[str, str]:
    return (str(identity.entra_tenant_id), str(identity.entra_object_id))


async def limit_imports(request: Request, identity: IdentityDep) -> None:
    decision = _limits(request).imports.hit(_key(identity))
    if not decision.allowed:
        raise _rejected("import", decision.retry_after_seconds)


async def limit_reports(request: Request, identity: IdentityDep) -> AsyncIterator[None]:
    limits = _limits(request)
    decision = limits.reports.hit(_key(identity))
    if not decision.allowed:
        raise _rejected("report", decision.retry_after_seconds)
    if not limits.report_concurrency.try_acquire():
        raise _rejected("report_concurrency", REPORT_BUSY_RETRY_AFTER_SECONDS)
    try:
        yield
    finally:
        limits.report_concurrency.release()


ImportRateLimit = Annotated[None, Depends(limit_imports)]
ReportRateLimit = Annotated[None, Depends(limit_reports)]
