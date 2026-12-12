"""Fælles header-/query-parametre for tenant-scopede v1-routere (04 components.parameters)."""

import uuid
from typing import Annotated

from fastapi import Header, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.application.idempotency import IdempotentRequest, MutationResponse
from app.application.pagination import DEFAULT_LIMIT, MAX_LIMIT
from app.domain.errors import RequestValidationFailedError

# X-Tenant-ID er påkrævet og `format: uuid` (04 TenantHeader); kun en selector (ORG-006).
TenantHeader = Annotated[uuid.UUID, Header(alias="X-Tenant-ID")]
IfMatchHeader = Annotated[str, Header(alias="If-Match")]
IdempotencyKeyHeader = Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=100)]
LimitQuery = Annotated[int, Query(alias="limit", ge=1, le=MAX_LIMIT)]
CursorQuery = Annotated[str | None, Query(alias="cursor", max_length=512)]
DEFAULT_PAGE_LIMIT = DEFAULT_LIMIT


def require_properties(body: BaseModel) -> set[str]:
    """04 `minProperties: 1` for PATCH-bodies; returnerer de angivne felter."""
    fields = set(body.model_fields_set)
    if not fields:
        raise RequestValidationFailedError("body", "At least one property is required")
    return fields


def idempotent_request(
    key: str, operation_id: str, path_params: dict[str, str], body: BaseModel
) -> IdempotentRequest:
    return IdempotentRequest(
        key=key,
        operation_id=operation_id,
        path_params=path_params,
        payload=body.model_dump(mode="json", by_alias=True, exclude_unset=True),
    )


def mutation_response(result: MutationResponse) -> JSONResponse:
    return JSONResponse(status_code=result.status, content=result.body)
