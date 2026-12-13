"""Rene domæneregler for risici og vurderinger (06 §6 Fase 6; CR-2026-12-12-fase6-risks).

Ingen I/O. Databasen er sidste værn (02 triggere/constraints); reglerne her giver stabile,
feltspecifikke fejl før skrivning.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from enum import StrEnum

from app.domain.errors import ConflictError, FieldIssue, RequestValidationFailedError


class Status(StrEnum):
    """04 RiskStatus."""

    DRAFT = "DRAFT"
    OPEN = "OPEN"
    MITIGATING = "MITIGATING"
    ACCEPTED = "ACCEPTED"
    CLOSED = "CLOSED"


# RSK-028: fleksible skift mellem de aktive statusser.
ACTIVE_STATUSES = frozenset({Status.OPEN, Status.MITIGATING, Status.ACCEPTED})


class InvalidStatusTransitionError(ConflictError):
    default_message = "The requested status transition is not allowed"


class RiskDeletedError(ConflictError):
    default_message = "The risk is in the trash"


class RiskNotDeletedError(ConflictError):
    default_message = "The risk is not in the trash"


class NoEffectiveMatrixError(ConflictError):
    default_message = "No published effective matrix exists for the unit"


def require_status_change(current: Status, target: Status) -> None:
    """F6-03: `changeRiskStatus` kun mellem aktive statusser og til en anden status."""
    if target not in ACTIVE_STATUSES or current not in ACTIVE_STATUSES or current == target:
        raise InvalidStatusTransitionError()


def require_closable(current: Status) -> None:
    """F6-03: lukning fra en aktiv status (kladder aktiveres først; lukket → genåbn)."""
    if current not in ACTIVE_STATUSES:
        raise InvalidStatusTransitionError()


def require_reopenable(current: Status) -> None:
    """RSK-029/RSK-032: kun Closed kan genåbnes, og altid til Open."""
    if current is not Status.CLOSED:
        raise InvalidStatusTransitionError()


def require_activatable(current: Status) -> None:
    """RSK-010: aktivering er Draft → Open."""
    if current is not Status.DRAFT:
        raise InvalidStatusTransitionError()


def closed_at_for(closed_on: date | None, now: datetime) -> datetime | None:
    """F6-04: `closedOn` → `closed_at`. `None` = transaktionstidspunkt (DB `now()`).

    En fremtidig dato afvises; dagens dato bruger transaktionstidspunktet; en tidligere dato
    gemmes som 00:00 UTC.
    """
    today = now.astimezone(UTC).date()
    if closed_on is None or closed_on == today:
        return None
    if closed_on > today:
        raise RequestValidationFailedError("body.closedOn", "closedOn cannot be in the future")
    return datetime.combine(closed_on, time.min, tzinfo=UTC)


def is_blank(value: str | None) -> bool:
    return value is None or not value.strip()


@dataclass(frozen=True, slots=True)
class ActivationFacts:
    """Det, aktiveringen kræver (01 §6.3; 05 §7.8 aktiveringspanel)."""

    objective_id_set: bool
    objective_active: bool
    category_id_set: bool
    category_active: bool
    risk_event: str | None
    cause: str | None
    consequence: str | None
    has_inherent: bool
    has_residual: bool


def activation_issues(facts: ActivationFacts) -> list[FieldIssue]:
    """F6-06: én feltfejl pr. mangel. Target og risikoansvarlig er ikke krav (UX-A08)."""
    issues: list[FieldIssue] = []
    if not facts.objective_id_set:
        issues.append(FieldIssue("risk.objectiveId", "Risk Objective is required"))
    elif not facts.objective_active:
        issues.append(FieldIssue("risk.objectiveId", "Risk Objective is inactive"))
    if not facts.category_id_set:
        issues.append(FieldIssue("risk.categoryId", "Risk category is required"))
    elif not facts.category_active:
        issues.append(FieldIssue("risk.categoryId", "Risk category is inactive"))
    for path, value in (
        ("risk.riskEvent", facts.risk_event),
        ("risk.cause", facts.cause),
        ("risk.consequence", facts.consequence),
    ):
        if is_blank(value):
            issues.append(FieldIssue(path, "Field is required for activation"))
    if not facts.has_inherent:
        issues.append(FieldIssue("assessment.inherent", "A saved Inherent Risk is required"))
    if not facts.has_residual:
        issues.append(FieldIssue("assessment.residual", "A saved Residual Risk is required"))
    return issues


# Felter, der er obligatoriske for alle ikke-kladder (02 ck_risk_activation_fields).
REQUIRED_WHEN_ACTIVE = (
    "risk_event",
    "cause",
    "consequence",
    "risk_objective_id",
    "risk_category_id",
)
_API_FIELD = {
    "risk_event": "body.riskEvent",
    "cause": "body.cause",
    "consequence": "body.consequence",
    "risk_objective_id": "body.objectiveId",
    "risk_category_id": "body.categoryId",
}


def active_risk_field_issues(status: Status, values: dict[str, object]) -> list[FieldIssue]:
    """F6-07: en aktiv/lukket risiko kan ikke få obligatoriske felter nulstillet."""
    if status is Status.DRAFT:
        return []
    issues: list[FieldIssue] = []
    for column in REQUIRED_WHEN_ACTIVE:
        if column not in values:
            continue
        value = values[column]
        if value is None or (isinstance(value, str) and not value.strip()):
            issues.append(FieldIssue(_API_FIELD[column], "Field is required for an active risk"))
    return issues


def is_review_overdue(status: Status, next_review: date | None, today: date) -> bool:
    """F6-08 (FOL-002): overskredet revurdering gælder kun aktive risici."""
    return next_review is not None and next_review < today and status in ACTIVE_STATUSES


def target_issues(has_target: bool, action_ids: Sequence[object] | None) -> list[FieldIssue]:
    """F6-13: Target kræver mindst én handling; handlinger kræver Target (02 completeness)."""
    ids = list(action_ids or [])
    if has_target and not ids:
        return [
            FieldIssue(
                "body.targetActionIds", "Target Risk requires at least one mitigating action"
            )
        ]
    if not has_target and ids:
        return [FieldIssue("body.targetActionIds", "Action references require a Target Risk")]
    return []


def raise_if_issues(issues: Iterable[FieldIssue]) -> None:
    collected = list(issues)
    if collected:
        raise RequestValidationFailedError.many(collected)


class RegisterSort(StrEnum):
    """04 listOwnedRisks `sort`."""

    RISK_CODE = "riskCode"
    TITLE = "title"
    STATUS = "status"
    RESIDUAL_SCORE = "residualScore"
    NEXT_REVIEW_DATE = "nextReviewDate"
    UPDATED_AT = "updatedAt"


# F6-08: NULL-værdier sorteres deterministisk via sentinel (keyset kræver ikke-NULL nøgler).
NULL_SCORE_SENTINEL = 0
NULL_REVIEW_SENTINEL = date(9999, 12, 31)
