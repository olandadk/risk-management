"""Risikokladde, kernefelter og livscyklus (06 §6 Fase 6; RSK-001–RSK-033, DEL-001–DEL-008).

Alle operationer kører i én tenanttransaktion. Adgang følger CR-2026-12-12-fase6-risks F6-01:
læsning kræver en synlig ejer- eller tilknyttet enhed (ellers 404); skrivning kræver
TENANT_ADMIN eller aktivt medlemskab af ejerenheden (ellers 403). Mutationer bruger
`If-Match` (ADR-0001) og POST-mutationer desuden `Idempotency-Key` (F4-08). Audit skrives i
samme transaktion (RSK-011, RSK-033, DEL-006).
"""

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from app.application.audit import (
    ACTION_RISK_ACTIVATED,
    ACTION_RISK_CLOSED,
    ACTION_RISK_CREATED,
    ACTION_RISK_DELETED,
    ACTION_RISK_OWNERSHIP_TRANSFERRED,
    ACTION_RISK_REOPENED,
    ACTION_RISK_RESTORED,
    ACTION_RISK_STATUS_CHANGED,
    ACTION_RISK_UPDATED,
    OBJECT_RISK,
    correlation_reference,
)
from app.application.idempotency import (
    IdempotentRequest,
    JsonBody,
    MutationResponse,
    run_idempotent,
)
from app.application.pagination import Page, decode_cursor, make_page
from app.application.tenant_context import TenantContextFactory
from app.application.units import UNSET, load_visible_unit
from app.domain.errors import (
    NotFoundError,
    PreconditionFailedError,
    RequestValidationFailedError,
)
from app.domain.identity import EntraIdentity
from app.domain.policy import Principal, can_see_unit, require_unit_work
from app.domain.risks import (
    ActivationFacts,
    RegisterSort,
    RiskDeletedError,
    RiskNotDeletedError,
    Status,
    activation_issues,
    active_risk_field_issues,
    closed_at_for,
    is_blank,
    raise_if_issues,
    require_activatable,
    require_closable,
    require_reopenable,
    require_status_change,
)
from app.infrastructure.db.enums import AssessmentType, RiskStatus, UnitType
from app.infrastructure.db.models import RiskCategory, RiskObjective
from app.infrastructure.db.repositories.audit import append_audit_event
from app.infrastructure.db.repositories.catalogs import CatalogRepository
from app.infrastructure.db.repositories.risks import NewRisk, RiskRecord, RiskRepository
from app.infrastructure.db.repositories.units import UnitRecord, UnitRepository
from app.infrastructure.db.repository import CasOutcome
from app.infrastructure.db.tenant_session import TenantSession

__all__ = [
    "UNSET",
    "NewDraft",
    "OwnershipTransfer",
    "RegisterQuery",
    "RiskChanges",
    "RiskService",
    "api_status",
    "db_status",
    "load_readable_risk",
    "require_catalog_item",
    "require_target_unit",
    "review_overdue_today",
]


def api_status(status: RiskStatus) -> Status:
    return Status(status.value.upper())


def db_status(status: Status) -> RiskStatus:
    return RiskStatus(status.value.lower())


# (audit-handlingstype, kolonneværdier til CAS-opdateringen)
LifecycleChange = tuple[str, dict[str, Any]]


@dataclass(frozen=True, slots=True)
class NewDraft:
    title: str
    risk_event: str
    cause: str | None = None
    consequence: str | None = None
    objective_id: uuid.UUID | None = None
    category_id: uuid.UUID | None = None
    owner_user_id: uuid.UUID | None = None
    next_review_date: date | None = None


@dataclass(frozen=True, slots=True)
class RiskChanges:
    title: str = UNSET
    risk_event: str = UNSET
    cause: str | None = UNSET
    consequence: str | None = UNSET
    objective_id: uuid.UUID | None = UNSET
    category_id: uuid.UUID | None = UNSET
    owner_user_id: uuid.UUID | None = UNSET
    next_review_date: date | None = UNSET


@dataclass(frozen=True, slots=True)
class OwnershipTransfer:
    """04 RiskTransfer (RSK-027, F7-04)."""

    new_owner_unit_type: UnitType
    new_owner_unit_id: uuid.UUID
    objective_id: uuid.UUID
    category_id: uuid.UUID
    reason: str | None


@dataclass(frozen=True, slots=True)
class RegisterQuery:
    search: str | None
    status: Status | None
    sort: RegisterSort
    descending: bool
    limit: int
    cursor: str | None


def snapshot(risk: RiskRecord) -> dict[str, Any]:
    """Auditværdier (01 §12.3). Ingen personnavne – kun ID'er (IAM-014)."""

    def iso(value: date | datetime | None) -> str | None:
        return value.isoformat() if value is not None else None

    return {
        "riskCode": risk.business_id,
        "title": risk.title,
        "status": api_status(risk.status).value,
        "ownerUnitId": str(risk.owner_unit.id),
        "objectiveId": str(risk.objective.id) if risk.objective else None,
        "categoryId": str(risk.category.id) if risk.category else None,
        "ownerUserId": str(risk.owner.id) if risk.owner else None,
        "riskEvent": risk.risk_event,
        "cause": risk.cause,
        "consequence": risk.consequence,
        "nextReviewDate": iso(risk.next_review_date),
        "closedAt": iso(risk.closed_at),
        "closureReason": risk.closure_reason,
        "deletedAt": iso(risk.deleted_at),
    }


def _require_text(value: str, path: str) -> str:
    if is_blank(value):
        raise RequestValidationFailedError(path, "Value must not be blank")
    return value


async def require_catalog_item(
    tx: TenantSession,
    model: type[RiskObjective] | type[RiskCategory],
    item_id: uuid.UUID,
    owner_unit_id: uuid.UUID,
    path: str,
) -> None:
    """F6-07 (OBJ-001, OBJ-005, CAT-005, OBJ-007): tenantniveau eller lokalt for ejerenheden
    og aktivt, når det vælges."""
    item = await CatalogRepository(tx, model).get(item_id)
    if (
        item is None
        or (item.unit_id is not None and item.unit_id != owner_unit_id)
        or not item.is_active
    ):
        raise RequestValidationFailedError(
            path, "Must reference an active tenant-level or owner-unit catalog item"
        )


async def require_target_unit(
    tx: TenantSession,
    principal: Principal,
    unit_type: UnitType,
    unit_id: uuid.UUID,
    path: str,
) -> UnitRecord:
    """F7-02/F7-04: målenhed for tilknytning eller ejerskifte.

    Enheden skal findes med den angivne type, være aktiv og synlig for kalderen (F4-05).
    Alle afvisninger giver samme 422, så usynlige enheders eksistens ikke afsløres.
    """
    unit = await UnitRepository(tx).get(unit_id)
    if (
        unit is None
        or unit.unit_type != unit_type
        or not unit.is_active
        or not can_see_unit(principal, unit.id, unit_is_active=unit.is_active)
    ):
        raise RequestValidationFailedError(path, "Must reference an active unit visible to you")
    return unit


async def _require_owner_user(
    repo: RiskRepository, owner_unit_id: uuid.UUID, user_id: uuid.UUID
) -> None:
    """F6-07 (RSK-026, 05 §6.3): risikoansvarlig er aktivt medlem af ejerenheden."""
    if not await repo.active_member(owner_unit_id, user_id):
        raise RequestValidationFailedError(
            "body.ownerUserId", "ownerUserId must be an active member of the owner unit"
        )


async def load_readable_risk(
    tx: TenantSession, principal: Principal, risk_id: uuid.UUID, *, with_links: bool = False
) -> RiskRecord:
    """F6-01: synlig ejerenhed eller synlig tilknyttet enhed – ellers 404 (UX-A03)."""
    repo = RiskRepository(tx)
    risk = await repo.get(risk_id, with_links=with_links)
    if risk is None:
        raise NotFoundError()
    if can_see_unit(principal, risk.owner_unit.id, unit_is_active=risk.owner_unit_is_active):
        return risk
    units = UnitRepository(tx)
    for linked_id in await repo.linked_unit_ids(risk_id):
        if principal.unit_role(linked_id) is None:
            continue
        unit = await units.get(linked_id)
        if unit is not None and can_see_unit(principal, unit.id, unit_is_active=unit.is_active):
            return risk
    raise NotFoundError()


class RiskService:
    def __init__(self, contexts: TenantContextFactory) -> None:
        self._contexts = contexts

    # ------------------------------------------------------------------ fælles

    async def _audit(
        self,
        tx: TenantSession,
        principal: Principal,
        action: str,
        risk: RiskRecord,
        *,
        before: dict[str, Any] | None,
        after: dict[str, Any] | None = None,
    ) -> None:
        correlation_id, request_id = correlation_reference()
        await append_audit_event(
            tx,
            actor_user_id=principal.user_id,
            action_type=action,
            object_type=OBJECT_RISK,
            object_id=risk.id,
            before=before,
            after=after if after is not None else snapshot(risk),
            correlation_id=correlation_id,
            request_id=request_id,
            unit_id=risk.owner_unit.id,
        )

    async def _writable(
        self, tx: TenantSession, principal: Principal, risk_id: uuid.UUID
    ) -> RiskRecord:
        risk = await load_readable_risk(tx, principal, risk_id)
        require_unit_work(principal, risk.owner_unit.id)
        return risk

    async def _reload(self, tx: TenantSession, risk_id: uuid.UUID) -> RiskRecord:
        risk = await RiskRepository(tx).get(risk_id, with_links=True)
        if risk is None:  # pragma: no cover – rækken blev netop opdateret
            raise NotFoundError()
        return risk

    @staticmethod
    async def _cas(
        tx: TenantSession, risk_id: uuid.UUID, expected_version: int, values: dict[str, Any]
    ) -> None:
        result = await RiskRepository(tx).update_if_version(risk_id, expected_version, values)
        if result.outcome is CasOutcome.NOT_FOUND:
            raise NotFoundError()
        if result.outcome is CasOutcome.VERSION_MISMATCH:
            raise PreconditionFailedError()

    # ------------------------------------------------------------------ lister

    async def list_owned(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        unit_type: UnitType,
        unit_id: uuid.UUID,
        query: RegisterQuery,
    ) -> Page[RiskRecord]:
        after = _decode_register_cursor(query.cursor, query.sort, query.descending)
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            await load_visible_unit(tx, principal, unit_type, unit_id)
            rows = await RiskRepository(tx).list_owned(
                unit_id,
                search=query.search,
                status=db_status(query.status) if query.status else None,
                sort=query.sort,
                descending=query.descending,
                limit=query.limit,
                after=after,
            )
        sort_keys = {record.id: key for record, key in rows}
        prefix = [query.sort.value, "desc" if query.descending else "asc"]
        return make_page(
            [record for record, _ in rows],
            query.limit,
            lambda r: (*prefix, _cursor_value(sort_keys[r.id]), r.business_id, r.id),
        )

    async def list_linked(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        unit_type: UnitType,
        unit_id: uuid.UUID,
        query: RegisterQuery,
    ) -> Page[RiskRecord]:
        """UX-006/LNK-011 (F7-10): risici ejet af andre enheder, som enheden er tilknyttet."""
        after = _decode_register_cursor(query.cursor, query.sort, query.descending)
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            await load_visible_unit(tx, principal, unit_type, unit_id)
            rows = await RiskRepository(tx).list_linked(
                unit_id,
                search=query.search,
                status=db_status(query.status) if query.status else None,
                sort=query.sort,
                descending=query.descending,
                limit=query.limit,
                after=after,
            )
        sort_keys = {record.id: key for record, key in rows}
        prefix = [query.sort.value, "desc" if query.descending else "asc"]
        return make_page(
            [record for record, _ in rows],
            query.limit,
            lambda r: (*prefix, _cursor_value(sort_keys[r.id]), r.business_id, r.id),
        )

    async def list_deleted(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        unit_type: UnitType,
        unit_id: uuid.UUID,
        limit: int,
        cursor: str | None,
    ) -> Page[RiskRecord]:
        after = _decode_trash_cursor(cursor)
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            await load_visible_unit(tx, principal, unit_type, unit_id)
            rows = await RiskRepository(tx).list_deleted(unit_id, limit, after)
        return make_page(rows, limit, lambda r: (_cursor_value(r.deleted_at), r.id))

    # ------------------------------------------------------------------ læsning

    async def get(
        self, identity: EntraIdentity, selected_tenant_id: uuid.UUID, risk_id: uuid.UUID
    ) -> RiskRecord:
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            return await load_readable_risk(tx, principal, risk_id, with_links=True)

    # ------------------------------------------------------------------ opret

    async def create_draft(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        unit_type: UnitType,
        unit_id: uuid.UUID,
        request: IdempotentRequest,
        data: NewDraft,
        to_body: Callable[[RiskRecord], JsonBody],
    ) -> MutationResponse:
        """RSK-001/RSK-002: kladde med titel, foreløbig Risk Event og ejerenhed; Risk ID straks."""
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            await load_visible_unit(tx, principal, unit_type, unit_id)
            require_unit_work(principal, unit_id)

            async def mutate() -> tuple[int, JsonBody]:
                repo = RiskRepository(tx)
                title = _require_text(data.title, "body.title")
                risk_event = _require_text(data.risk_event, "body.riskEvent")
                if data.objective_id is not None:
                    await require_catalog_item(
                        tx, RiskObjective, data.objective_id, unit_id, "body.objectiveId"
                    )
                if data.category_id is not None:
                    await require_catalog_item(
                        tx, RiskCategory, data.category_id, unit_id, "body.categoryId"
                    )
                if data.owner_user_id is not None:
                    await _require_owner_user(repo, unit_id, data.owner_user_id)
                risk_id = await repo.create(
                    NewRisk(
                        owner_unit_id=unit_id,
                        title=title,
                        risk_event=risk_event,
                        cause=data.cause,
                        consequence=data.consequence,
                        risk_objective_id=data.objective_id,
                        risk_category_id=data.category_id,
                        owner_user_id=data.owner_user_id,
                        next_review_date=data.next_review_date,
                    ),
                    principal.user_id,
                )
                risk = await self._reload(tx, risk_id)
                await self._audit(tx, principal, ACTION_RISK_CREATED, risk, before=None)
                return 201, to_body(risk)

            return await run_idempotent(tx, request, principal.user_id, mutate)

    # ------------------------------------------------------------------ opdatér

    async def update(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        risk_id: uuid.UUID,
        expected_version: int,
        changes: RiskChanges,
    ) -> RiskRecord:
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            before = await self._writable(tx, principal, risk_id)
            if before.is_deleted:
                raise RiskDeletedError()
            repo = RiskRepository(tx)
            owner_unit_id = before.owner_unit.id
            values: dict[str, Any] = {}
            if changes.title is not UNSET:
                values["title"] = _require_text(changes.title, "body.title")
            if changes.risk_event is not UNSET:
                values["risk_event"] = _require_text(changes.risk_event, "body.riskEvent")
            if changes.cause is not UNSET:
                values["cause"] = changes.cause
            if changes.consequence is not UNSET:
                values["consequence"] = changes.consequence
            if changes.next_review_date is not UNSET:
                values["next_review_date"] = changes.next_review_date
            current_objective = before.objective.id if before.objective else None
            if changes.objective_id is not UNSET:
                values["risk_objective_id"] = changes.objective_id
                if changes.objective_id is not None and changes.objective_id != current_objective:
                    await require_catalog_item(
                        tx, RiskObjective, changes.objective_id, owner_unit_id, "body.objectiveId"
                    )
            current_category = before.category.id if before.category else None
            if changes.category_id is not UNSET:
                values["risk_category_id"] = changes.category_id
                if changes.category_id is not None and changes.category_id != current_category:
                    await require_catalog_item(
                        tx, RiskCategory, changes.category_id, owner_unit_id, "body.categoryId"
                    )
            current_owner = before.owner.id if before.owner else None
            if changes.owner_user_id is not UNSET:
                values["owner_user_id"] = changes.owner_user_id
                if changes.owner_user_id is not None and changes.owner_user_id != current_owner:
                    await _require_owner_user(repo, owner_unit_id, changes.owner_user_id)
            raise_if_issues(active_risk_field_issues(api_status(before.status), values))
            if before.version != expected_version:
                raise PreconditionFailedError()
            values["updated_by"] = principal.user_id
            await self._cas(tx, risk_id, expected_version, values)
            after = await self._reload(tx, risk_id)
            await self._audit(tx, principal, ACTION_RISK_UPDATED, after, before=snapshot(before))
            return after

    # ------------------------------------------------------------------ livscyklus (POST)

    async def _lifecycle(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        risk_id: uuid.UUID,
        expected_version: int,
        request: IdempotentRequest,
        to_body: Callable[[RiskRecord], JsonBody],
        apply: Callable[[TenantSession, Principal, RiskRecord], Awaitable[LifecycleChange]],
        *,
        allow_deleted: bool = False,
        audit_extra: dict[str, Any] | None = None,
    ) -> MutationResponse:
        """Fælles ramme: adgang → idempotens → lås → If-Match → regel → CAS → audit."""
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            await self._writable(tx, principal, risk_id)

            async def mutate() -> tuple[int, JsonBody]:
                repo = RiskRepository(tx)
                await repo.lock(risk_id)
                before = await repo.get(risk_id)
                if before is None:  # pragma: no cover – låst og netop læst
                    raise NotFoundError()
                if before.is_deleted and not allow_deleted:
                    raise RiskDeletedError()
                if before.version != expected_version:
                    raise PreconditionFailedError()
                action, values = await apply(tx, principal, before)
                values["updated_by"] = principal.user_id
                await self._cas(tx, risk_id, expected_version, values)
                after = await self._reload(tx, risk_id)
                await self._audit(
                    tx,
                    principal,
                    action,
                    after,
                    before=snapshot(before),
                    after={**snapshot(after), **(audit_extra or {})},
                )
                return 200, to_body(after)

            return await run_idempotent(tx, request, principal.user_id, mutate)

    async def activate(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        risk_id: uuid.UUID,
        expected_version: int,
        request: IdempotentRequest,
        to_body: Callable[[RiskRecord], JsonBody],
    ) -> MutationResponse:
        """RSK-010/RSK-011 og 01 §6.3: atomisk Draft → Open efter fuld tjekliste (F6-06)."""

        async def apply(
            _tx: TenantSession, _principal: Principal, risk: RiskRecord
        ) -> tuple[str, dict[str, Any]]:
            require_activatable(api_status(risk.status))
            values = risk.current.values if risk.current else {}
            raise_if_issues(
                activation_issues(
                    ActivationFacts(
                        objective_id_set=risk.objective is not None,
                        objective_active=bool(risk.objective and risk.objective.is_active),
                        category_id_set=risk.category is not None,
                        category_active=bool(risk.category and risk.category.is_active),
                        risk_event=risk.risk_event,
                        cause=risk.cause,
                        consequence=risk.consequence,
                        has_inherent=AssessmentType.INHERENT in values,
                        has_residual=AssessmentType.RESIDUAL in values,
                    )
                )
            )
            return ACTION_RISK_ACTIVATED, {"status": RiskStatus.OPEN}

        return await self._lifecycle(
            identity, selected_tenant_id, risk_id, expected_version, request, to_body, apply
        )

    async def change_status(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        risk_id: uuid.UUID,
        expected_version: int,
        request: IdempotentRequest,
        target: Status,
        reason: str | None,
        to_body: Callable[[RiskRecord], JsonBody],
    ) -> MutationResponse:
        """RSK-028: fleksible skift mellem Open, Mitigating og Accepted (F6-03)."""

        async def apply(
            tx: TenantSession, _principal: Principal, risk: RiskRecord
        ) -> tuple[str, dict[str, Any]]:
            require_status_change(api_status(risk.status), target)
            await RiskRepository(tx).set_status_reason(reason)
            return ACTION_RISK_STATUS_CHANGED, {"status": db_status(target)}

        return await self._lifecycle(
            identity, selected_tenant_id, risk_id, expected_version, request, to_body, apply
        )

    async def close(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        risk_id: uuid.UUID,
        expected_version: int,
        request: IdempotentRequest,
        reason: str,
        closed_on: date | None,
        to_body: Callable[[RiskRecord], JsonBody],
    ) -> MutationResponse:
        """RSK-029/RSK-030/RSK-033: lukning med begrundelse og dato (F6-04)."""
        reason = _require_text(reason, "body.reason")
        closed_at = closed_at_for(closed_on, datetime.now(UTC))

        async def apply(
            _tx: TenantSession, _principal: Principal, risk: RiskRecord
        ) -> tuple[str, dict[str, Any]]:
            require_closable(api_status(risk.status))
            values: dict[str, Any] = {"status": RiskStatus.CLOSED, "closure_reason": reason}
            if closed_at is not None:
                values["closed_at"] = closed_at
            return ACTION_RISK_CLOSED, values

        return await self._lifecycle(
            identity, selected_tenant_id, risk_id, expected_version, request, to_body, apply
        )

    async def reopen(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        risk_id: uuid.UUID,
        expected_version: int,
        request: IdempotentRequest,
        to_body: Callable[[RiskRecord], JsonBody],
    ) -> MutationResponse:
        """RSK-029/RSK-032: genåbning sætter altid Open; DB rydder lukkefelterne."""

        async def apply(
            tx: TenantSession, _principal: Principal, risk: RiskRecord
        ) -> tuple[str, dict[str, Any]]:
            require_reopenable(api_status(risk.status))
            await RiskRepository(tx).set_status_reason(None)
            return ACTION_RISK_REOPENED, {"status": RiskStatus.OPEN}

        return await self._lifecycle(
            identity, selected_tenant_id, risk_id, expected_version, request, to_body, apply
        )

    async def restore(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        risk_id: uuid.UUID,
        expected_version: int,
        request: IdempotentRequest,
        to_body: Callable[[RiskRecord], JsonBody],
    ) -> MutationResponse:
        """DEL-004/DEL-005/DEL-008: gendannelse bevarer status og alle relationer."""

        async def apply(
            _tx: TenantSession, _principal: Principal, risk: RiskRecord
        ) -> tuple[str, dict[str, Any]]:
            if not risk.is_deleted:
                raise RiskNotDeletedError()
            return ACTION_RISK_RESTORED, {"deleted_at": None, "deleted_by": None}

        return await self._lifecycle(
            identity,
            selected_tenant_id,
            risk_id,
            expected_version,
            request,
            to_body,
            apply,
            allow_deleted=True,
        )

    async def transfer(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        risk_id: uuid.UUID,
        expected_version: int,
        request: IdempotentRequest,
        data: OwnershipTransfer,
        to_body: Callable[[RiskRecord], JsonBody],
    ) -> MutationResponse:
        """RSK-027/LNK-003 (F7-04): ny ejerenhed; UUID, Risk ID og historik bevares.

        `record_risk_history()` skriver `risk_ownership_history`. Objective og kategori skal
        være gyldige for den nye ejer. Var den nye ejer tilknyttet, fjernes tilknytningen, fordi
        ejeren ikke også kan være tilknyttet (02). Risikoansvarlig bevares kun, hvis personen er
        aktivt medlem af den nye ejer (02 `validate_risk_write`).
        """

        async def apply(
            tx: TenantSession, principal: Principal, risk: RiskRecord
        ) -> tuple[str, dict[str, Any]]:
            repo = RiskRepository(tx)
            unit = await require_target_unit(
                tx,
                principal,
                data.new_owner_unit_type,
                data.new_owner_unit_id,
                "body.newOwnerUnitId",
            )
            if unit.id == risk.owner_unit.id:
                raise RequestValidationFailedError(
                    "body.newOwnerUnitId", "The new owner unit must differ from the current owner"
                )
            await require_catalog_item(
                tx, RiskObjective, data.objective_id, unit.id, "body.objectiveId"
            )
            await require_catalog_item(
                tx, RiskCategory, data.category_id, unit.id, "body.categoryId"
            )
            if risk.status is not RiskStatus.DRAFT:
                # F7-17 (02 `validate_risk_activation_assessment`): en aktiv risiko kræver en
                # gemt Inherent+Residual-vurdering fra ejerenheden – også efter ejerskifte.
                current = (await repo.current_assessments([(risk.id, unit.id)])).get(
                    (risk.id, unit.id)
                )
                values = current.values if current else {}
                if AssessmentType.INHERENT not in values or AssessmentType.RESIDUAL not in values:
                    raise RequestValidationFailedError(
                        "body.newOwnerUnitId",
                        "An active risk can only be transferred to a unit that has saved its "
                        "own assessment (Inherent and Residual)",
                    )
            if unit.id in await repo.linked_unit_ids(risk.id):
                await repo.delete_link(risk.id, unit.id)
            keep_owner = risk.owner is not None and await repo.active_member(unit.id, risk.owner.id)
            return ACTION_RISK_OWNERSHIP_TRANSFERRED, {
                "owner_unit_id": unit.id,
                "risk_objective_id": data.objective_id,
                "risk_category_id": data.category_id,
                "owner_user_id": risk.owner.id if keep_owner and risk.owner else None,
            }

        return await self._lifecycle(
            identity,
            selected_tenant_id,
            risk_id,
            expected_version,
            request,
            to_body,
            apply,
            audit_extra={"reason": data.reason},
        )

    async def soft_delete(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        risk_id: uuid.UUID,
        expected_version: int,
        reason: str,
    ) -> None:
        """DEL-001/DEL-002/DEL-006: soft delete med begrundelse i auditloggen (flow 8.6)."""
        reason = _require_text(reason, "body.reason")
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            before = await self._writable(tx, principal, risk_id)
            if before.is_deleted:
                raise RiskDeletedError()
            if before.version != expected_version:
                raise PreconditionFailedError()
            await self._cas(
                tx,
                risk_id,
                expected_version,
                {
                    "deleted_at": datetime.now(UTC),
                    "deleted_by": principal.user_id,
                    "updated_by": principal.user_id,
                },
            )
            after = await self._reload(tx, risk_id)
            await self._audit(
                tx,
                principal,
                ACTION_RISK_DELETED,
                after,
                before=snapshot(before),
                after={**snapshot(after), "reason": reason},
            )


# --------------------------------------------------------------------------- cursorer


def _cursor_value(value: Any) -> str:
    if isinstance(value, datetime | date):
        return value.isoformat()
    return str(value)


def _decode_register_cursor(
    cursor: str | None, sort: RegisterSort, descending: bool
) -> tuple[Any, str, uuid.UUID] | None:
    values = decode_cursor(cursor, 5)
    if values is None:
        return None
    sort_name, direction, raw, business_id, raw_id = values
    if sort_name != sort.value or direction != ("desc" if descending else "asc"):
        raise RequestValidationFailedError("query.cursor", "Cursor does not match sort")
    try:
        key: Any
        match sort:
            case RegisterSort.STATUS | RegisterSort.RESIDUAL_SCORE:
                key = int(raw)
            case RegisterSort.NEXT_REVIEW_DATE:
                key = date.fromisoformat(raw)
            case RegisterSort.UPDATED_AT:
                key = datetime.fromisoformat(raw)
            case _:
                key = raw
        return key, business_id, uuid.UUID(raw_id)
    except ValueError:
        raise RequestValidationFailedError("query.cursor", "Invalid cursor") from None


def _decode_trash_cursor(cursor: str | None) -> tuple[datetime, uuid.UUID] | None:
    values = decode_cursor(cursor, 2)
    if values is None:
        return None
    try:
        return datetime.fromisoformat(values[0]), uuid.UUID(values[1])
    except ValueError:
        raise RequestValidationFailedError("query.cursor", "Invalid cursor") from None


def review_overdue_today() -> date:
    """Dags dato (UTC) til `isReviewOverdue` (F6-08)."""
    return datetime.now(UTC).date()
