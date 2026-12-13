"""Opfølgningslog og eksterne dokumentlinks (01 §12.2, §13; FOL-010/FOL-011, DOC-001–DOC-005).

Adgang (F7-01, F7-06, F7-07): læsning kræver en læsbar risiko (ellers 404). Skrivning kræver
TENANT_ADMIN eller aktivt medlemskab af ejerenheden (ellers 403); en tilknyttet enhed har
fuld læseadgang (LNK-009). Operationerne deklarerer ikke 409, så en soft-deletet risiko
behandles som ikke-fundet for mutationer (samme mønster som F6-05 for kladder).

En logpost ændrer aldrig status eller vurdering (FOL-010). Backend henter aldrig indholdet bag
et dokumentlink (DOC-002, Gate E).
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.application.audit import (
    ACTION_DOCUMENT_LINK_CREATED,
    ACTION_DOCUMENT_LINK_DELETED,
    ACTION_FOLLOW_UP_ENTRY_CREATED,
    OBJECT_DOCUMENT_LINK,
    OBJECT_FOLLOW_UP_ENTRY,
    correlation_reference,
)
from app.application.idempotency import (
    IdempotentRequest,
    JsonBody,
    MutationResponse,
    run_idempotent,
)
from app.application.pagination import Page, decode_cursor, make_page
from app.application.risks import load_readable_risk
from app.application.tenant_context import TenantContextFactory
from app.domain.document_links import url_issue
from app.domain.errors import FieldIssue, NotFoundError, RequestValidationFailedError
from app.domain.identity import EntraIdentity
from app.domain.policy import Principal, require_unit_work
from app.domain.risks import is_blank, raise_if_issues
from app.infrastructure.db.enums import FollowUpType
from app.infrastructure.db.repositories.audit import append_audit_event
from app.infrastructure.db.repositories.records import (
    DocumentLinkRecord,
    DocumentLinkRepository,
    FollowUpRecord,
    FollowUpRepository,
)
from app.infrastructure.db.repositories.risks import RiskRecord
from app.infrastructure.db.tenant_session import TenantSession


@dataclass(frozen=True, slots=True)
class NewDocumentLink:
    title: str
    url: str
    document_type: str | None


async def _writable_risk(tx: TenantSession, principal: Principal, risk_id: uuid.UUID) -> RiskRecord:
    risk = await load_readable_risk(tx, principal, risk_id)
    require_unit_work(principal, risk.owner_unit.id)
    return risk


async def _audit(
    tx: TenantSession,
    principal: Principal,
    *,
    action: str,
    object_type: str,
    object_id: uuid.UUID,
    risk: RiskRecord,
    before: dict[str, Any] | None,
    after: dict[str, Any] | None,
) -> None:
    correlation_id, request_id = correlation_reference()
    await append_audit_event(
        tx,
        actor_user_id=principal.user_id,
        action_type=action,
        object_type=object_type,
        object_id=object_id,
        before=before,
        after=after,
        correlation_id=correlation_id,
        request_id=request_id,
        unit_id=risk.owner_unit.id,
    )


def _document_snapshot(link: DocumentLinkRecord) -> dict[str, Any]:
    return {
        "riskId": str(link.risk_id),
        "title": link.title,
        "url": link.url,
        "documentType": link.document_type,
    }


class FollowUpService:
    def __init__(self, contexts: TenantContextFactory) -> None:
        self._contexts = contexts

    async def list(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        risk_id: uuid.UUID,
        limit: int,
        cursor: str | None,
    ) -> Page[FollowUpRecord]:
        after = _decode_time_cursor(cursor)
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            await load_readable_risk(tx, principal, risk_id)
            rows = await FollowUpRepository(tx).list_for_risk(risk_id, limit, after)
        return make_page(rows, limit, lambda r: (r.created_at.isoformat(), r.id))

    async def create(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        risk_id: uuid.UUID,
        request: IdempotentRequest,
        entry_type: FollowUpType,
        text: str,
        to_body: Callable[[FollowUpRecord], JsonBody],
    ) -> MutationResponse:
        """01 §12.2: type, tekst, bruger og tidspunkt (sidstnævnte sættes af serveren)."""
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            risk = await _writable_risk(tx, principal, risk_id)

            async def mutate() -> tuple[int, JsonBody]:
                if risk.is_deleted:
                    raise NotFoundError()
                if is_blank(text):
                    raise RequestValidationFailedError("body.text", "Value must not be blank")
                repo = FollowUpRepository(tx)
                entry_id = await repo.create(risk_id, entry_type, text, principal.user_id)
                entry = await repo.get(entry_id)
                if entry is None:  # pragma: no cover
                    raise NotFoundError()
                # Fritekst gemmes ikke i auditposten; selve posten er uforanderlig (F7-14).
                await _audit(
                    tx,
                    principal,
                    action=ACTION_FOLLOW_UP_ENTRY_CREATED,
                    object_type=OBJECT_FOLLOW_UP_ENTRY,
                    object_id=entry.id,
                    risk=risk,
                    before=None,
                    after={"riskId": str(risk_id), "entryType": entry.entry_type.value.upper()},
                )
                return 201, to_body(entry)

            return await run_idempotent(tx, request, principal.user_id, mutate)


class DocumentLinkService:
    def __init__(self, contexts: TenantContextFactory) -> None:
        self._contexts = contexts

    async def list(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        risk_id: uuid.UUID,
        limit: int,
        cursor: str | None,
    ) -> Page[DocumentLinkRecord]:
        after = _decode_time_cursor(cursor)
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            await load_readable_risk(tx, principal, risk_id)
            rows = await DocumentLinkRepository(tx).list_for_risk(risk_id, limit, after)
        return make_page(rows, limit, lambda r: (r.created_at.isoformat(), r.id))

    async def create(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        risk_id: uuid.UUID,
        request: IdempotentRequest,
        data: NewDocumentLink,
        to_body: Callable[[DocumentLinkRecord], JsonBody],
    ) -> MutationResponse:
        """DOC-001/DOC-005: eksternt HTTPS-link med titel og valgfri dokumenttype."""
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            risk = await _writable_risk(tx, principal, risk_id)

            async def mutate() -> tuple[int, JsonBody]:
                if risk.is_deleted:
                    raise NotFoundError()
                issues: list[FieldIssue] = []
                if is_blank(data.title):
                    issues.append(FieldIssue("body.title", "Value must not be blank"))
                problem = url_issue(data.url)
                if problem is not None:
                    issues.append(FieldIssue("body.url", problem))
                raise_if_issues(issues)
                document_type = (
                    data.document_type.strip()
                    if data.document_type and data.document_type.strip()
                    else None
                )
                repo = DocumentLinkRepository(tx)
                link_id = await repo.create(
                    risk_id, data.title.strip(), data.url, document_type, principal.user_id
                )
                link = await repo.get(risk_id, link_id)
                if link is None:  # pragma: no cover
                    raise NotFoundError()
                await _audit(
                    tx,
                    principal,
                    action=ACTION_DOCUMENT_LINK_CREATED,
                    object_type=OBJECT_DOCUMENT_LINK,
                    object_id=link.id,
                    risk=risk,
                    before=None,
                    after=_document_snapshot(link),
                )
                return 201, to_body(link)

            return await run_idempotent(tx, request, principal.user_id, mutate)

    async def delete(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        risk_id: uuid.UUID,
        link_id: uuid.UUID,
    ) -> None:
        """DOC-005: fjernelse auditlogges; dokumentet i det eksterne system røres ikke."""
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            risk = await _writable_risk(tx, principal, risk_id)
            if risk.is_deleted:
                raise NotFoundError()
            repo = DocumentLinkRepository(tx)
            link = await repo.get(risk_id, link_id)
            if link is None:
                raise NotFoundError()
            await repo.delete(link_id)
            await _audit(
                tx,
                principal,
                action=ACTION_DOCUMENT_LINK_DELETED,
                object_type=OBJECT_DOCUMENT_LINK,
                object_id=link.id,
                risk=risk,
                before=_document_snapshot(link),
                after=None,
            )


def _decode_time_cursor(cursor: str | None) -> tuple[datetime, uuid.UUID] | None:
    values = decode_cursor(cursor, 2)
    if values is None:
        return None
    try:
        return datetime.fromisoformat(values[0]), uuid.UUID(values[1])
    except ValueError:
        raise RequestValidationFailedError("query.cursor", "Invalid cursor") from None
