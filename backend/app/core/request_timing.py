"""Varighed pr. request (06 Fase 8 exit »p95-mål kan måles«; F8-12).

Logger én struktureret linje pr. HTTP-request med metode, rute-*template* (ingen ID'er eller
query-værdier), statuskode og `durationMs`. p95 pr. rute beregnes ud fra loggen; selve
verifikationen med realistiske data hører til Fase 12. Ingen headers, tokens eller body logges.
"""

import logging
import time

from starlette.routing import Match
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.correlation import get_correlation_id

logger = logging.getLogger("app.request")

UNMATCHED_ROUTE = "<unmatched>"


def route_template(scope: Scope) -> str:
    """Rute-template (fx `/api/v1/units/{unitType}/{unitId}/dashboard/summary`).

    Kaldes efter routing. Routeren lægger den matchede route og dens `path_params` i scope.
    FastAPI ≥ 0.16x bevarer inkluderede routere som indlejrede objekter, så topniveauet har ingen
    `APIRoute` at matche mod. Templaten er routens `path_format`. Et evt. præfiks (fx `/api/v1`)
    udledes ved at fjerne den konkrete rutesti fra request-stien; det indeholder ingen ID'er.
    """
    route = scope.get("route")
    template = getattr(route, "path_format", None)
    if isinstance(template, str):
        params = {k: str(v) for k, v in (scope.get("path_params") or {}).items()}
        try:
            concrete = template.format(**params)
        except (KeyError, IndexError, ValueError):
            return template
        path = str(scope.get("path", ""))
        return path[: len(path) - len(concrete)] + template if path.endswith(concrete) else template
    app = scope.get("app")
    router = getattr(app, "router", None)
    for candidate in getattr(router, "routes", []):
        match, _ = candidate.matches(scope)
        if match is Match.FULL:
            return str(
                getattr(candidate, "path_format", getattr(candidate, "path", UNMATCHED_ROUTE))
            )
    return UNMATCHED_ROUTE


class RequestTimingMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = time.perf_counter()
        status = 500

        async def send_with_status(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = int(message["status"])
            await send(message)

        try:
            await self.app(scope, receive, send_with_status)
        finally:
            logger.info(
                "request completed",
                extra={
                    "fields": {
                        "method": scope.get("method"),
                        "route": route_template(scope),
                        "status": status,
                        "durationMs": round((time.perf_counter() - started) * 1000, 1),
                        "correlationId": get_correlation_id(),
                    }
                },
            )
