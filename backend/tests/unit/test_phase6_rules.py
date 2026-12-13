"""Fase 6 domæneregler (CR-2026-12-12-fase6-risks): status, aktivering, lukkedato, review,
Target, If-Match `*` og policy for risici."""

import uuid
from datetime import UTC, date, datetime
from types import MappingProxyType

import pytest

from app.api.headers import parse_if_match_or_star
from app.domain.errors import (
    AccessDeniedError,
    FieldIssue,
    RequestValidationFailedError,
)
from app.domain.policy import Principal, TenantRoleName, UnitRoleName, require_unit_work
from app.domain.risks import (
    ActivationFacts,
    InvalidStatusTransitionError,
    Status,
    activation_issues,
    active_risk_field_issues,
    closed_at_for,
    is_review_overdue,
    raise_if_issues,
    require_activatable,
    require_closable,
    require_reopenable,
    require_status_change,
    target_issues,
)
from app.domain.tenant_scope import TenantScope

ACTIVE = (Status.OPEN, Status.MITIGATING, Status.ACCEPTED)


@pytest.mark.parametrize("current", list(Status))
@pytest.mark.parametrize("target", list(Status))
def test_status_change_matrix(current: Status, target: Status) -> None:
    allowed = current in ACTIVE and target in ACTIVE and current != target
    if allowed:
        require_status_change(current, target)
    else:
        with pytest.raises(InvalidStatusTransitionError):
            require_status_change(current, target)


@pytest.mark.parametrize("current", list(Status))
def test_close_reopen_activate_sources(current: Status) -> None:
    for check, ok in (
        (require_closable, current in ACTIVE),
        (require_reopenable, current is Status.CLOSED),
        (require_activatable, current is Status.DRAFT),
    ):
        if ok:
            check(current)
        else:
            with pytest.raises(InvalidStatusTransitionError):
                check(current)


def test_closed_at_for_dates() -> None:
    now = datetime(2026, 12, 12, 15, 30, tzinfo=UTC)
    assert closed_at_for(None, now) is None
    assert closed_at_for(date(2026, 12, 12), now) is None
    assert closed_at_for(date(2026, 12, 1), now) == datetime(2026, 12, 1, tzinfo=UTC)
    with pytest.raises(RequestValidationFailedError) as exc:
        closed_at_for(date(2026, 12, 13), now)
    assert exc.value.path == "body.closedOn"


def _facts(**overrides: object) -> ActivationFacts:
    base: dict[str, object] = {
        "objective_id_set": True,
        "objective_active": True,
        "category_id_set": True,
        "category_active": True,
        "risk_event": "e",
        "cause": "c",
        "consequence": "k",
        "has_inherent": True,
        "has_residual": True,
    }
    return ActivationFacts(**{**base, **overrides})  # type: ignore[arg-type]


def test_activation_checklist_reports_every_gap() -> None:
    assert activation_issues(_facts()) == []
    issues = activation_issues(
        _facts(
            objective_id_set=False,
            category_active=False,
            cause="  ",
            consequence=None,
            has_inherent=False,
            has_residual=False,
        )
    )
    assert [i.path for i in issues] == [
        "risk.objectiveId",
        "risk.categoryId",
        "risk.cause",
        "risk.consequence",
        "assessment.inherent",
        "assessment.residual",
    ]


def test_active_risk_cannot_clear_required_fields() -> None:
    values: dict[str, object] = {"cause": None, "title": "x", "risk_category_id": None}
    assert active_risk_field_issues(Status.DRAFT, values) == []
    paths = [i.path for i in active_risk_field_issues(Status.CLOSED, values)]
    assert paths == ["body.cause", "body.categoryId"]


def test_review_overdue_only_for_active_risks() -> None:
    today = date(2026, 12, 12)
    past = date(2026, 12, 1)
    assert is_review_overdue(Status.OPEN, past, today)
    assert not is_review_overdue(Status.DRAFT, past, today)
    assert not is_review_overdue(Status.CLOSED, past, today)
    assert not is_review_overdue(Status.OPEN, today, today)
    assert not is_review_overdue(Status.OPEN, None, today)


def test_target_requires_actions_and_vice_versa() -> None:
    assert target_issues(False, []) == []
    assert target_issues(True, [uuid.uuid4()]) == []
    assert [i.path for i in target_issues(True, [])] == ["body.targetActionIds"]
    assert [i.path for i in target_issues(False, [uuid.uuid4()])] == ["body.targetActionIds"]


def test_many_issues_error_and_raise_helper() -> None:
    raise_if_issues([])
    with pytest.raises(RequestValidationFailedError) as exc:
        raise_if_issues([FieldIssue("a", "x"), FieldIssue("b", "y")])
    assert [i.path for i in exc.value.issues] == ["a", "b"]
    with pytest.raises(ValueError):
        RequestValidationFailedError.many([])


@pytest.mark.parametrize(("value", "expected"), [("*", None), (" * ", None), ('"3"', 3), ("4", 4)])
def test_if_match_or_star(value: str, expected: int | None) -> None:
    assert parse_if_match_or_star(value) == expected


@pytest.mark.parametrize("value", ["**", 'W/"1"', "0", "abc"])
def test_if_match_or_star_rejects_invalid(value: str) -> None:
    with pytest.raises(RequestValidationFailedError):
        parse_if_match_or_star(value)


def test_unit_work_policy() -> None:
    unit, other = uuid.uuid4(), uuid.uuid4()

    def principal(roles: set[TenantRoleName], units: dict[uuid.UUID, UnitRoleName]) -> Principal:
        return Principal(
            scope=TenantScope(uuid.uuid4()),
            user_id=uuid.uuid4(),
            tenant_roles=frozenset(roles),
            unit_roles=MappingProxyType(units),
        )

    require_unit_work(principal({TenantRoleName.TENANT_ADMIN}, {}), unit)
    require_unit_work(principal({TenantRoleName.MEMBER}, {unit: UnitRoleName.USER}), unit)
    require_unit_work(principal({TenantRoleName.MEMBER}, {unit: UnitRoleName.UNIT_ADMIN}), unit)
    with pytest.raises(AccessDeniedError):
        require_unit_work(principal({TenantRoleName.MEMBER}, {other: UnitRoleName.USER}), unit)
