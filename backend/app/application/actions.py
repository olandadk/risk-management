"""Mitigerende handlinger (01 §11; ACT-001–ACT-008; LNK-005; F7-05).

Adgang (F7-01): læsning kræver en læsbar risiko (ellers 404). Fælles handlinger skrives af
TENANT_ADMIN eller aktive medlemmer af ejerenheden; lokale handlinger af TENANT_ADMIN eller
aktive medlemmer af den lokale enhed (ellers 403). En tilknyttet enhed kan derfor ikke oprette
fælles handlinger (05 §7.10). Handlinger ændrer aldrig vurderinger (ACT-006, ASM-008).
"""

import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from app.application.audit import (
    ACTION_MITIGATING_ACTION_CREATED,
    ACTION_MITIGATING_ACTION_UPDATED,
    OBJECT_MITIGATING_ACTION,
    correlation_reference,
)
from app.application.idempotency import (
    IdempotentRequest,
    JsonBody,
    MutationResponse,
    run_idempotent,
)
from app.application.pagination import Page, decode_cursor, make_page
from app.application.risks import UNSET, load_readable_risk
from app.application.tenant_context import TenantContextFactory
from app.domain.actions import Scope, ScopeInput, Status, completed_at_for, scope_issues
from app.domain.errors import (
    FieldIssue,
    NotFoundError,
    PreconditionFailedError,
    RequestValidationFailedError,
)
from app.domain.identity import EntraIdentity
from app.domain.policy import Principal, require_unit_work
from app.domain.risks import RiskDeletedError, is_blank, raise_if_issues
from app.infrastructure.db.enums import ActionScope, ActionStatus, UnitType
from app.infrastructure.db.repositories.actions import ActionRecord, ActionRepository, NewAction
from app.infrastructure.db.repositories.audit import append_audit_event
from app.infrastructure.db.repositories.risks import RiskRecord
from app.infrastructure.db.repository import CasOutcome
from app.infrastructure.db.tenant_session import TenantSession


def api_action_status(status: ActionStatus) -> Status:
    return Status(status.value.upper())


def db_action_status(status: Status) -> ActionStatus:
    return ActionStatus(status.value.lower())


@dataclass(frozen=True, slots=True)
class ActionInput:
    """04 MitigatingActionInput."""

    description: str
    responsible_user_id: uuid.UUID
    deadline: date
    status: Status
    expected_effect: str
    scope: Scope
    local_unit_type: UnitType | None
    local_unit_id: uuid.UUID | None
    relevant_unit_ids: Sequence[uuid.UUID]


@dataclass(frozen=True, slots=True)
class ActionChanges:
    """04 MitigatingActionUpdate (`minProperties: 1`). Scope kan ikke ændres."""

    description: str = UNSET
    responsible_user_id: uuid.UUID = UNSET
    deadline: date = UNSET
    status: Status = UNSET
    expected_effect: str = UNSET
    relevant_unit_ids: Sequence[uuid.UUID] = UNSET


def action_snapshot(action: ActionRecord) -> dict[str, Any]:
    """Auditværdier (01 §12.3). Kun ID'er for personer (IAM-014)."""
    return {
        "riskId": str(action.risk_id),
        "scope": action.scope.value.upper(),
        "localUnitId": str(action.local_unit.id) if action.local_unit else None,
        "description": action.description,
        "responsibleUserId": str(action.responsible.id),
        "deadline": action.deadline.isoformat(),
        "status": api_action_status(action.status).value,
        "expectedEffect": action.expected_effect,
        "relevantUnitIds": [str(u) for u in action.relevant_unit_ids],
    }


def _risk_unit_ids(risk: RiskRecord) -> set[uuid.UUID]:
    return {risk.owner_unit.id, *(link.unit.id for link in risk.linked_units)}


def _text_issues(values: dict[str, str]) -> list[FieldIssue]:
    return [
        FieldIssue(f"body.{name}", "Value must not be blank")
        for name, value in values.items()
        if is_blank(value)
    ]


async def _require_responsible(
    repo: ActionRepository, unit_ids: Sequence[uuid.UUID], user_id: uuid.UUID
) -> None:
    """05 §7.10 »Ansvarlig … gyldig i relevant scope« (F7-05)."""
    if not await repo.active_member_of_any(unit_ids, user_id):
        raise RequestValidationFailedError(
            "body.responsibleUserId",
            "responsibleUserId must be an active member of a unit in the action's scope",
        )


def _responsible_units(
    scope: ActionScope, risk: RiskRecord, local: uuid.UUID | None
) -> list[uuid.UUID]:
    if scope is ActionScope.LOCAL and local is not None:
        return [local]
    return sorted(_risk_unit_ids(risk), key=str)


class ActionService:
    def __init__(self, contexts: TenantContextFactory) -> None:
        self._contexts = contexts

    async def _audit(
        self,
        tx: TenantSession,
        principal: Principal,
        action_type: str,
        action: ActionRecord,
        risk: RiskRecord,
        before: dict[str, Any] | None,
    ) -> None:
        correlation_id, request_id = correlation_reference()
        await append_audit_event(
            tx,
            actor_user_id=principal.user_id,
            action_type=action_type,
            object_type=OBJECT_MITIGATING_ACTION,
            object_id=action.id,
            before=before,
            after=action_snapshot(action),
            correlation_id=correlation_id,
            request_id=request_id,
            unit_id=action.local_unit.id if action.local_unit else risk.owner_unit.id,
        )

    async def list(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        risk_id: uuid.UUID,
        limit: int,
        cursor: str | None,
    ) -> Page[ActionRecord]:
        """LNK-009: alle med læseadgang til risikoen ser fælles og lokale handlinger."""
        after = _decode_action_cursor(cursor)
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            await load_readable_risk(tx, principal, risk_id)
            rows = await ActionRepository(tx).list_for_risk(risk_id, limit, after)
        return make_page(
            rows, limit, lambda a: (a.deadline.isoformat(), a.created_at.isoformat(), a.id)
        )

    async def create(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        risk_id: uuid.UUID,
        request: IdempotentRequest,
        data: ActionInput,
        to_body: Callable[[ActionRecord], JsonBody],
    ) -> MutationResponse:
        """ACT-001–ACT-004: fælles eller lokal handling for risikoen."""
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            risk = await load_readable_risk(tx, principal, risk_id, with_links=True)
            unit_ids = _risk_unit_ids(risk)
            if data.scope is Scope.COMMON:
                require_unit_work(principal, risk.owner_unit.id)
            elif data.local_unit_id in unit_ids:
                require_unit_work(principal, data.local_unit_id)

            async def mutate() -> tuple[int, JsonBody]:
                if risk.is_deleted:
                    raise RiskDeletedError()
                issues = scope_issues(
                    ScopeInput(
                        scope=data.scope,
                        local_unit_id=data.local_unit_id,
                        local_unit_type_set=data.local_unit_type is not None,
                        relevant_unit_ids=data.relevant_unit_ids,
                    ),
                    unit_ids,
                )
                issues += _text_issues(
                    {"description": data.description, "expectedEffect": data.expected_effect}
                )
                local_unit = None
                if data.scope is Scope.LOCAL and data.local_unit_id in unit_ids:
                    local_unit = _unit_type_of(risk, data.local_unit_id)
                    if local_unit != data.local_unit_type:
                        issues.append(
                            FieldIssue(
                                "body.localUnitType", "localUnitType does not match the unit"
                            )
                        )
                raise_if_issues(issues)
                repo = ActionRepository(tx)
                scope = ActionScope(data.scope.value.lower())
                local_id = data.local_unit_id if scope is ActionScope.LOCAL else None
                await _require_responsible(
                    repo, _responsible_units(scope, risk, local_id), data.responsible_user_id
                )
                now = datetime.now(UTC)
                action_id = await repo.create(
                    NewAction(
                        risk_id=risk_id,
                        scope=scope,
                        unit_id=local_id,
                        description=data.description,
                        responsible_user_id=data.responsible_user_id,
                        deadline=data.deadline,
                        status=db_action_status(data.status),
                        expected_effect=data.expected_effect,
                        completed_at=completed_at_for(data.status, None, None, now),
                    ),
                    principal.user_id,
                )
                if scope is ActionScope.COMMON and data.relevant_unit_ids:
                    await repo.replace_relevant_units(
                        action_id, data.relevant_unit_ids, principal.user_id
                    )
                action = await repo.get(action_id)
                if action is None:  # pragma: no cover
                    raise NotFoundError()
                await self._audit(
                    tx, principal, ACTION_MITIGATING_ACTION_CREATED, action, risk, before=None
                )
                return 201, to_body(action)

            return await run_idempotent(tx, request, principal.user_id, mutate)

    async def update(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        action_id: uuid.UUID,
        expected_version: int,
        changes: ActionChanges,
    ) -> ActionRecord:
        """ACT-005: ændringer registreres i handlingshistorikken (trigger) og auditloggen."""
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            repo = ActionRepository(tx)
            before = await repo.get(action_id)
            if before is None:
                raise NotFoundError()
            risk = await load_readable_risk(tx, principal, before.risk_id, with_links=True)
            if before.scope is ActionScope.LOCAL and before.local_unit is not None:
                require_unit_work(principal, before.local_unit.id)
            else:
                require_unit_work(principal, risk.owner_unit.id)
            if risk.is_deleted:
                raise RiskDeletedError()

            values: dict[str, Any] = {}
            issues: list[FieldIssue] = []
            if changes.description is not UNSET:
                values["description"] = changes.description
            if changes.expected_effect is not UNSET:
                values["expected_effect"] = changes.expected_effect
            issues += _text_issues(
                {
                    k: v
                    for k, v in (
                        ("description", changes.description),
                        ("expectedEffect", changes.expected_effect),
                    )
                    if v is not UNSET
                }
            )
            if changes.deadline is not UNSET:
                values["deadline"] = changes.deadline
            if changes.relevant_unit_ids is not UNSET:
                if before.scope is not ActionScope.COMMON:
                    issues.append(
                        FieldIssue(
                            "body.relevantUnitIds", "Only common actions can have relevant units"
                        )
                    )
                elif any(u not in _risk_unit_ids(risk) for u in changes.relevant_unit_ids):
                    issues.append(
                        FieldIssue(
                            "body.relevantUnitIds",
                            "Relevant units must be the owner unit or units linked to the risk",
                        )
                    )
            raise_if_issues(issues)
            if (
                changes.responsible_user_id is not UNSET
                and changes.responsible_user_id != before.responsible.id
            ):
                local = before.local_unit.id if before.local_unit else None
                await _require_responsible(
                    repo,
                    _responsible_units(before.scope, risk, local),
                    changes.responsible_user_id,
                )
                values["responsible_user_id"] = changes.responsible_user_id
            if changes.status is not UNSET:
                values["status"] = db_action_status(changes.status)
                values["completed_at"] = completed_at_for(
                    changes.status,
                    api_action_status(before.status),
                    before.completed_at,
                    datetime.now(UTC),
                )
            if before.version != expected_version:
                raise PreconditionFailedError()
            values["updated_by"] = principal.user_id
            result = await repo.update_if_version(action_id, expected_version, values)
            if result.outcome is CasOutcome.NOT_FOUND:
                raise NotFoundError()
            if result.outcome is CasOutcome.VERSION_MISMATCH:
                raise PreconditionFailedError()
            if changes.relevant_unit_ids is not UNSET:
                await repo.replace_relevant_units(
                    action_id, changes.relevant_unit_ids, principal.user_id
                )
            after = await repo.get(action_id)
            if after is None:  # pragma: no cover
                raise NotFoundError()
            await self._audit(
                tx,
                principal,
                ACTION_MITIGATING_ACTION_UPDATED,
                after,
                risk,
                before=action_snapshot(before),
            )
            return after


def _unit_type_of(risk: RiskRecord, unit_id: uuid.UUID | None) -> UnitType | None:
    if unit_id == risk.owner_unit.id:
        return risk.owner_unit.unit_type
    return next(
        (link.unit.unit_type for link in risk.linked_units if link.unit.id == unit_id), None
    )


def _decode_action_cursor(cursor: str | None) -> tuple[date, datetime, uuid.UUID] | None:
    values = decode_cursor(cursor, 3)
    if values is None:
        return None
    try:
        return (
            date.fromisoformat(values[0]),
            datetime.fromisoformat(values[1]),
            uuid.UUID(values[2]),
        )
    except ValueError:
        raise RequestValidationFailedError("query.cursor", "Invalid cursor") from None
