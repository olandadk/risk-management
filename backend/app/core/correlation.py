"""Korrelations-ID pr. request (`X-Correlation-ID`, 04 components.parameters.CorrelationId).

En klientleveret værdi accepteres kun, hvis den er 1-100 tegn fra et sikkert tegnsæt;
ellers genereres en ny UUID v4. Værdien spejles i svaret og bruges som `Problem.traceId`.
"""

import re
import uuid
from contextvars import ContextVar

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

CORRELATION_HEADER = "X-Correlation-ID"
MAX_LENGTH = 100  # 04: components.parameters.CorrelationId.schema.maxLength
_VALID = re.compile(r"^[A-Za-z0-9._:\-]{1,100}$")

_correlation_id: ContextVar[str | None] = ContextVar("correlation_id", default=None)


def is_valid_correlation_id(value: str) -> bool:
    return bool(_VALID.fullmatch(value))


def new_correlation_id() -> str:
    return str(uuid.uuid4())


def get_correlation_id() -> str:
    current = _correlation_id.get()
    return current if current is not None else new_correlation_id()


class CorrelationIdMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = None
        for name, value in scope["headers"]:
            if name == b"x-correlation-id":
                incoming = value.decode("latin-1")
                break
        correlation_id = (
            incoming
            if incoming is not None and is_valid_correlation_id(incoming)
            else new_correlation_id()
        )
        token = _correlation_id.set(correlation_id)

        async def send_with_header(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers[CORRELATION_HEADER] = correlation_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_header)
        finally:
            _correlation_id.reset(token)
