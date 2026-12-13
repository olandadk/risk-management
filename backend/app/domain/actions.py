"""Mitigerende handlinger – rene domæneregler (01 §11; ACT-001–ACT-008; F7-05).

En handling er enten fælles for risikoen (`COMMON`) eller lokal for én enhed (`LOCAL`).
Afslutning ændrer aldrig vurderinger (ACT-006, ASM-008) – reglen her rører kun handlingen.
"""

import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from app.domain.errors import FieldIssue


class Scope(StrEnum):
    """04 ActionScope."""

    COMMON = "COMMON"
    LOCAL = "LOCAL"


class Status(StrEnum):
    """04 ActionStatus (ACT-008)."""

    NOT_STARTED = "NOT_STARTED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True, slots=True)
class ScopeInput:
    scope: Scope
    local_unit_id: uuid.UUID | None
    local_unit_type_set: bool
    relevant_unit_ids: Sequence[uuid.UUID]


def scope_issues(data: ScopeInput, risk_unit_ids: Collection[uuid.UUID]) -> list[FieldIssue]:
    """F7-05: scope-kombinationer og relevante enheder (02 `ck_action_scope_unit`,
    `validate_action_scope`, `validate_action_unit_link`).

    `risk_unit_ids` er ejerenheden og risikoens tilknyttede enheder.
    """
    issues: list[FieldIssue] = []
    if data.scope is Scope.COMMON:
        if data.local_unit_id is not None or data.local_unit_type_set:
            issues.append(
                FieldIssue("body.localUnitId", "A common action cannot have a local unit")
            )
        unknown = [u for u in data.relevant_unit_ids if u not in risk_unit_ids]
        if unknown:
            issues.append(
                FieldIssue(
                    "body.relevantUnitIds",
                    "Relevant units must be the owner unit or units linked to the risk",
                )
            )
    else:
        if data.local_unit_id is None or not data.local_unit_type_set:
            issues.append(
                FieldIssue("body.localUnitId", "A local action requires localUnitType and unitId")
            )
        elif data.local_unit_id not in risk_unit_ids:
            issues.append(
                FieldIssue(
                    "body.localUnitId",
                    "The local unit must be the owner unit or a unit linked to the risk",
                )
            )
        if data.relevant_unit_ids:
            issues.append(
                FieldIssue("body.relevantUnitIds", "Only common actions can have relevant units")
            )
    return issues


def completed_at_for(
    new_status: Status, old_status: Status | None, old_completed_at: datetime | None, now: datetime
) -> datetime | None:
    """02 `ck_action_completion`: `completed_at` er sat præcis når status er Completed.

    Forbliver handlingen Completed, bevares det oprindelige tidspunkt.
    """
    if new_status is not Status.COMPLETED:
        return None
    if old_status is Status.COMPLETED and old_completed_at is not None:
        return old_completed_at
    return now


def is_deadline_overdue(status: Status, deadline_passed: bool) -> bool:
    """UX-010: Completed eller Cancelled markeres aldrig som overskredet."""
    return deadline_passed and status in (Status.NOT_STARTED, Status.IN_PROGRESS)
