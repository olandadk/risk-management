"""Sikkerhedsheaders på alle API-svar (03 »CSP, HSTS«; 06 §6 Fase 12; Gate E).

API'et leverer kun JSON, Problem-svar og binære downloads. CSP'en er derfor maksimalt restriktiv
(intet må indlæses eller indrammes). Headers, som en handler allerede har sat, overskrives ikke.
SPA'ens CSP (Entra, tenantlogo, F3-07) sættes af frontendens nginx.
"""

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"


def security_headers(hsts_max_age_seconds: int) -> dict[str, str]:
    headers = {
        "Content-Security-Policy": API_CSP,
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "Cross-Origin-Opener-Policy": "same-origin",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
        # Tenantdata må ikke caches af browser eller mellemled (05 §15).
        "Cache-Control": "no-store",
    }
    if hsts_max_age_seconds > 0:
        headers["Strict-Transport-Security"] = f"max-age={hsts_max_age_seconds}; includeSubDomains"
    return headers


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp, *, hsts_max_age_seconds: int) -> None:
        self.app = app
        self._headers = security_headers(hsts_max_age_seconds)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in self._headers.items():
                    if name not in headers:
                        headers[name] = value
            await send(message)

        await self.app(scope, receive, send_with_headers)
