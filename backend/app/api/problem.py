"""Fælles RFC 9457-problemrespons (04 components.schemas.Problem / FieldError)."""

import logging
import traceback
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.correlation import get_correlation_id

logger = logging.getLogger(__name__)

PROBLEM_MEDIA_TYPE = "application/problem+json"

# TODO-CONTRACT: F1-01 – 04-api-spec.yaml definerer ikke et katalog over Problem.code.
# Koderne for 400-429 er afledt 1:1 af navnene i components.responses (VALIDATION_FAILED er
# spec'ens eksempel). METHOD_NOT_ALLOWED, INTERNAL_ERROR og SERVICE_UNAVAILABLE har intet
# kontraktgrundlag og afventer produktejerens beslutning (docs/contract-register.md).
PROBLEM_CODES: dict[int, str] = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    412: "PRECONDITION_FAILED",
    413: "PAYLOAD_TOO_LARGE",
    415: "UNSUPPORTED_MEDIA_TYPE",
    422: "VALIDATION_FAILED",
    429: "RATE_LIMITED",
    500: "INTERNAL_ERROR",
    503: "SERVICE_UNAVAILABLE",
}


def code_for_status(status: int) -> str:
    return PROBLEM_CODES.get(status, "INTERNAL_ERROR" if status >= 500 else "BAD_REQUEST")


class FieldError(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str
    message: str
    code: str | None = None


class Problem(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    type: str = "about:blank"
    title: str
    status: int
    detail: str | None = None
    instance: str | None = None
    code: str
    trace_id: str = Field(alias="traceId")
    errors: list[FieldError] | None = None


class ProblemError(Exception):
    """Kastes af application/api-lag for at returnere en standardiseret problem response."""

    def __init__(self, status: int, *, detail: str | None = None, code: str | None = None) -> None:
        super().__init__(detail or HTTPStatus(status).phrase)
        self.status = status
        self.detail = detail
        self.code = code or code_for_status(status)


def build_problem(
    status: int,
    *,
    detail: str | None = None,
    code: str | None = None,
    errors: list[FieldError] | None = None,
) -> Problem:
    return Problem(
        title=HTTPStatus(status).phrase,
        status=status,
        detail=detail,
        code=code or code_for_status(status),
        trace_id=get_correlation_id(),
        errors=errors,
    )


def problem_response(problem: Problem, headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=problem.status,
        content=problem.model_dump(by_alias=True, exclude_none=True),
        media_type=PROBLEM_MEDIA_TYPE,
        headers=headers,
    )


def _location(loc: tuple[Any, ...] | list[Any]) -> str:
    return ".".join(str(part) for part in loc)


async def _http_exception_handler(_: Request, exc: Exception) -> Response:
    assert isinstance(exc, StarletteHTTPException)  # noqa: S101 – registreret for typen
    # Detaljer fra framework-exceptions videregives ikke; titel/kode er tilstrækkelige.
    headers = dict(exc.headers) if exc.headers else None
    return problem_response(build_problem(exc.status_code), headers=headers)


async def _validation_exception_handler(_: Request, exc: Exception) -> Response:
    assert isinstance(exc, RequestValidationError)  # noqa: S101
    # Kun sti, standardbesked og fejltype – aldrig den indsendte værdi.
    errors = [
        FieldError(path=_location(err["loc"]), message=str(err["msg"]), code=str(err["type"]))
        for err in exc.errors()
    ]
    return problem_response(build_problem(422, errors=errors))


async def _problem_error_handler(_: Request, exc: Exception) -> Response:
    assert isinstance(exc, ProblemError)  # noqa: S101
    return problem_response(build_problem(exc.status, detail=exc.detail, code=exc.code))


def install_problem_handlers(app: FastAPI) -> None:
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)
    app.add_exception_handler(RequestValidationError, _validation_exception_handler)
    app.add_exception_handler(ProblemError, _problem_error_handler)


class UnhandledErrorMiddleware:
    """Fanger uventede fejl og returnerer 500 som Problem uden intern fejltekst.

    Ligger inden for CorrelationIdMiddleware, så svaret får korrelations-ID. Kun fejltype og
    stakrammer logges – ikke exception-beskeden, som kan indeholde brugerdata.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        started = False

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception as exc:
            logger.error(
                "unhandled exception",
                extra={
                    "fields": {
                        "errorType": type(exc).__name__,
                        "stack": "".join(traceback.format_tb(exc.__traceback__)),
                    }
                },
            )
            if started:
                raise
            response = problem_response(build_problem(500))
            await response(scope, receive, send)
