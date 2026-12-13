"""Opfølgningslog (04 tag Follow-up) og dokumentlinks (04 tag Documents).

`listFollowUpEntries`, `createFollowUpEntry`, `listDocumentLinks`, `createDocumentLink`,
`deleteDocumentLink`. `deleteDocumentLink` har ingen `If-Match` i 04 (CLAUDE.md §3-undtagelse).
"""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Path, Response
from fastapi.responses import JSONResponse

from app.api.auth import IdentityDep
from app.api.dependencies import DocumentLinkServiceDep, FollowUpServiceDep
from app.api.v1.common import (
    DEFAULT_PAGE_LIMIT,
    CursorQuery,
    IdempotencyKeyHeader,
    LimitQuery,
    TenantHeader,
    idempotent_request,
    mutation_response,
)
from app.api.v1.risks import user_out
from app.api.v1.schemas import (
    DocumentLinkIn,
    DocumentLinkListOut,
    DocumentLinkOut,
    FollowUpEntryIn,
    FollowUpEntryListOut,
    FollowUpEntryOut,
    PageMetaOut,
)
from app.application.follow_up import NewDocumentLink
from app.infrastructure.db.enums import FollowUpType
from app.infrastructure.db.repositories.records import DocumentLinkRecord, FollowUpRecord

follow_up_router = APIRouter(tags=["Follow-up"])
documents_router = APIRouter(tags=["Documents"])

RiskIdPath = Annotated[uuid.UUID, Path(alias="riskId")]
DocumentLinkIdPath = Annotated[uuid.UUID, Path(alias="documentLinkId")]


def to_follow_up_out(entry: FollowUpRecord) -> FollowUpEntryOut:
    return FollowUpEntryOut(
        id=entry.id,
        risk_id=entry.risk_id,
        entry_type=entry.entry_type.value.upper(),  # type: ignore[arg-type]
        text=entry.text,
        created_at=entry.created_at,
        created_by=user_out(entry.created_by),
    )


def to_document_out(link: DocumentLinkRecord) -> DocumentLinkOut:
    return DocumentLinkOut(
        id=link.id,
        risk_id=link.risk_id,
        title=link.title,
        url=link.url,
        document_type=link.document_type,
        created_at=link.created_at,
        created_by=user_out(link.created_by),
    )


def _follow_up_body(entry: FollowUpRecord) -> dict[str, Any]:
    return to_follow_up_out(entry).model_dump(mode="json", by_alias=True)


def _document_body(link: DocumentLinkRecord) -> dict[str, Any]:
    return to_document_out(link).model_dump(mode="json", by_alias=True)


# --------------------------------------------------------------------------- opfølgning


@follow_up_router.get(
    "/risks/{riskId}/follow-up-entries",
    operation_id="listFollowUpEntries",
    response_model=FollowUpEntryListOut,
)
async def list_follow_up_entries(
    risk_id: RiskIdPath,
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: FollowUpServiceDep,
    limit: LimitQuery = DEFAULT_PAGE_LIMIT,
    cursor: CursorQuery = None,
) -> FollowUpEntryListOut:
    page = await service.list(identity, x_tenant_id, risk_id, limit, cursor)
    return FollowUpEntryListOut(
        items=[to_follow_up_out(e) for e in page.items],
        meta=PageMetaOut(limit=page.limit, next_cursor=page.next_cursor, has_more=page.has_more),
    )


@follow_up_router.post(
    "/risks/{riskId}/follow-up-entries",
    operation_id="createFollowUpEntry",
    status_code=201,
    response_model=FollowUpEntryOut,
    response_class=JSONResponse,
)
async def create_follow_up_entry(
    risk_id: RiskIdPath,
    x_tenant_id: TenantHeader,
    idempotency_key: IdempotencyKeyHeader,
    body: FollowUpEntryIn,
    identity: IdentityDep,
    service: FollowUpServiceDep,
) -> JSONResponse:
    result = await service.create(
        identity,
        x_tenant_id,
        risk_id,
        idempotent_request(idempotency_key, "createFollowUpEntry", {"riskId": str(risk_id)}, body),
        FollowUpType(body.entry_type.lower()),
        body.text,
        _follow_up_body,
    )
    return mutation_response(result)


# --------------------------------------------------------------------------- dokumentlinks


@documents_router.get(
    "/risks/{riskId}/document-links",
    operation_id="listDocumentLinks",
    response_model=DocumentLinkListOut,
)
async def list_document_links(
    risk_id: RiskIdPath,
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: DocumentLinkServiceDep,
    limit: LimitQuery = DEFAULT_PAGE_LIMIT,
    cursor: CursorQuery = None,
) -> DocumentLinkListOut:
    page = await service.list(identity, x_tenant_id, risk_id, limit, cursor)
    return DocumentLinkListOut(
        items=[to_document_out(link) for link in page.items],
        meta=PageMetaOut(limit=page.limit, next_cursor=page.next_cursor, has_more=page.has_more),
    )


@documents_router.post(
    "/risks/{riskId}/document-links",
    operation_id="createDocumentLink",
    status_code=201,
    response_model=DocumentLinkOut,
    response_class=JSONResponse,
)
async def create_document_link(
    risk_id: RiskIdPath,
    x_tenant_id: TenantHeader,
    idempotency_key: IdempotencyKeyHeader,
    body: DocumentLinkIn,
    identity: IdentityDep,
    service: DocumentLinkServiceDep,
) -> JSONResponse:
    result = await service.create(
        identity,
        x_tenant_id,
        risk_id,
        idempotent_request(idempotency_key, "createDocumentLink", {"riskId": str(risk_id)}, body),
        NewDocumentLink(title=body.title, url=body.url, document_type=body.document_type),
        _document_body,
    )
    return mutation_response(result)


@documents_router.delete(
    "/risks/{riskId}/document-links/{documentLinkId}",
    operation_id="deleteDocumentLink",
    status_code=204,
)
async def delete_document_link(
    risk_id: RiskIdPath,
    document_link_id: DocumentLinkIdPath,
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: DocumentLinkServiceDep,
) -> Response:
    await service.delete(identity, x_tenant_id, risk_id, document_link_id)
    return Response(status_code=204)
