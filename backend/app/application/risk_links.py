"""Tilknytninger mellem en risiko og andre enheder (01 §8; LNK-001–LNK-005; F7-02/F7-03).

Kun ejerenheden vedligeholder tilknytningerne (LNK-003). Adgang: læsning kræver en læsbar
risiko (F6-01, ellers 404); skrivning kræver TENANT_ADMIN eller aktivt medlemskab af
ejerenheden (ellers 403). Audit skrives i samme transaktion (01 §12.3).
"""

import uuid
from collections.abc import Callable
from typing import Any

from app.application.audit import (
    ACTION_RISK_UNIT_LINK_CREATED,
    ACTION_RISK_UNIT_LINK_DELETED,
    OBJECT_RISK_UNIT_LINK,
    correlation_reference,
)
from app.application.idempotency import (
    IdempotentRequest,
    JsonBody,
    MutationResponse,
    run_idempotent,
)
from app.application.pagination import Page, decode_cursor, make_page
from app.application.risks import load_readable_risk, require_target_unit
from app.application.tenant_context import TenantContextFactory
from app.domain.errors import ConflictError, NotFoundError, RequestValidationFailedError
from app.domain.identity import EntraIdentity
from app.domain.policy import Principal, require_unit_work
from app.domain.risks import RiskDeletedError
from app.infrastructure.db.enums import UnitType
from app.infrastructure.db.repositories.audit import append_audit_event
from app.infrastructure.db.repositories.risks import LinkRecord, RiskRecord, RiskRepository
from app.infrastructure.db.tenant_session import TenantSession


class LinkExistsError(ConflictError):
    default_message = "The unit is already linked to the risk"


def _link_snapshot(risk: RiskRecord, link: LinkRecord) -> dict[str, Any]:
    return {
        "riskId": str(risk.id),
        "riskCode": risk.business_id,
        "linkId": str(link.id),
        "unitId": str(link.unit.id),
    }


async def _audit(
    tx: TenantSession,
    principal: Principal,
    action: str,
    risk: RiskRecord,
    link: LinkRecord,
    *,
    created: bool,
) -> None:
    correlation_id, request_id = correlation_reference()
    snap = _link_snapshot(risk, link)
    await append_audit_event(
        tx,
        actor_user_id=principal.user_id,
        action_type=action,
        object_type=OBJECT_RISK_UNIT_LINK,
        object_id=link.id,
        before=None if created else snap,
        after=snap if created else None,
        correlation_id=correlation_id,
        request_id=request_id,
        unit_id=risk.owner_unit.id,
    )


class RiskLinkService:
    def __init__(self, contexts: TenantContextFactory) -> None:
        self._contexts = contexts

    async def list(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        risk_id: uuid.UUID,
        limit: int,
        cursor: str | None,
    ) -> Page[LinkRecord]:
        """Tilknytninger sorteret på enhedskode og id (samme orden som `RiskDetail`)."""
        after = _decode_link_cursor(cursor)
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            risk = await load_readable_risk(tx, principal, risk_id, with_links=True)
        # Sortering og cursor-sammenligning sker samme sted (Python), uafhængigt af DB-kollation.
        ordered = sorted(risk.linked_units, key=lambda link: (link.unit.code, str(link.id)))
        links = [
            link
            for link in ordered
            if after is None or (link.unit.code, str(link.id)) > (after[0], str(after[1]))
        ]
        return make_page(links[: limit + 1], limit, lambda link: (link.unit.code, link.id))

    async def create(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        risk_id: uuid.UUID,
        request: IdempotentRequest,
        unit_type: UnitType,
        unit_id: uuid.UUID,
        to_body: Callable[[LinkRecord], JsonBody],
    ) -> MutationResponse:
        """LNK-002: tilknyt en anden aktiv, synlig enhed (F7-02)."""
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            risk = await load_readable_risk(tx, principal, risk_id, with_links=True)
            require_unit_work(principal, risk.owner_unit.id)

            async def mutate() -> tuple[int, JsonBody]:
                repo = RiskRepository(tx)
                await repo.lock(risk_id)
                current = await repo.get(risk_id, with_links=True)
                if current is None:  # pragma: no cover – låst og netop læst
                    raise NotFoundError()
                if current.is_deleted:
                    raise RiskDeletedError()
                unit = await require_target_unit(tx, principal, unit_type, unit_id, "body.unitId")
                if unit.id == current.owner_unit.id:
                    raise RequestValidationFailedError(
                        "body.unitId", "The owner unit cannot also be a linked unit"
                    )
                if any(link.unit.id == unit.id for link in current.linked_units):
                    raise LinkExistsError()
                link_id = await repo.create_link(risk_id, unit.id, principal.user_id)
                link = await repo.get_link(risk_id, link_id)
                if link is None:  # pragma: no cover
                    raise NotFoundError()
                await _audit(
                    tx, principal, ACTION_RISK_UNIT_LINK_CREATED, current, link, created=True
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
        """F7-03: fjern tilknytningen; enhedens gemte vurderinger og lokale handlinger bevares."""
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            risk = await load_readable_risk(tx, principal, risk_id, with_links=True)
            require_unit_work(principal, risk.owner_unit.id)
            link = next((link for link in risk.linked_units if link.id == link_id), None)
            if link is None:
                raise NotFoundError()
            if risk.is_deleted:
                raise RiskDeletedError()
            repo = RiskRepository(tx)
            await repo.lock(risk_id)
            await repo.delete_link(risk_id, link.unit.id)
            await _audit(tx, principal, ACTION_RISK_UNIT_LINK_DELETED, risk, link, created=False)


def _decode_link_cursor(cursor: str | None) -> tuple[str, uuid.UUID] | None:
    values = decode_cursor(cursor, 2)
    if values is None:
        return None
    try:
        return values[0], uuid.UUID(values[1])
    except ValueError:
        raise RequestValidationFailedError("query.cursor", "Invalid cursor") from None
