"""Fase 7 – rene domæneregler: handlingsscope, afslutningstidspunkt og dokument-URL'er."""

import uuid
from datetime import UTC, datetime

import pytest

from app.domain.actions import (
    Scope,
    ScopeInput,
    Status,
    completed_at_for,
    is_deadline_overdue,
    scope_issues,
)
from app.domain.document_links import MAX_URL_LENGTH, url_issue

OWNER = uuid.uuid4()
LINKED = uuid.uuid4()
OTHER = uuid.uuid4()
UNITS = {OWNER, LINKED}


def _paths(data: ScopeInput) -> list[str]:
    return [issue.path for issue in scope_issues(data, UNITS)]


def test_common_action_with_relevant_owner_and_linked_units_is_valid() -> None:
    assert _paths(ScopeInput(Scope.COMMON, None, False, [OWNER, LINKED])) == []


def test_common_action_rejects_local_unit_and_unrelated_relevant_units() -> None:
    assert _paths(ScopeInput(Scope.COMMON, OWNER, True, [OTHER])) == [
        "body.localUnitId",
        "body.relevantUnitIds",
    ]


@pytest.mark.parametrize("unit", [OWNER, LINKED])
def test_local_action_for_owner_or_linked_unit_is_valid(unit: uuid.UUID) -> None:
    assert _paths(ScopeInput(Scope.LOCAL, unit, True, [])) == []


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (ScopeInput(Scope.LOCAL, None, False, []), ["body.localUnitId"]),
        (ScopeInput(Scope.LOCAL, LINKED, False, []), ["body.localUnitId"]),
        (ScopeInput(Scope.LOCAL, OTHER, True, []), ["body.localUnitId"]),
        (ScopeInput(Scope.LOCAL, LINKED, True, [OWNER]), ["body.relevantUnitIds"]),
    ],
)
def test_local_action_scope_violations(data: ScopeInput, expected: list[str]) -> None:
    assert _paths(data) == expected


NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
EARLIER = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


def test_completed_at_set_on_completion_and_cleared_otherwise() -> None:
    """02 `ck_action_completion`; ACT-006: kun handlingen ændres."""
    assert completed_at_for(Status.COMPLETED, Status.IN_PROGRESS, None, NOW) == NOW
    assert completed_at_for(Status.COMPLETED, Status.COMPLETED, EARLIER, NOW) == EARLIER
    assert completed_at_for(Status.IN_PROGRESS, Status.COMPLETED, EARLIER, NOW) is None
    assert completed_at_for(Status.CANCELLED, None, None, NOW) is None


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (Status.NOT_STARTED, True),
        (Status.IN_PROGRESS, True),
        (Status.COMPLETED, False),
        (Status.CANCELLED, False),
    ],
)
def test_only_open_actions_are_overdue(status: Status, expected: bool) -> None:
    """UX-010: Completed/Cancelled markeres aldrig som overskredet."""
    assert is_deadline_overdue(status, deadline_passed=True) is expected
    assert is_deadline_overdue(status, deadline_passed=False) is False


@pytest.mark.parametrize(
    "url",
    [
        "https://contoso.sharepoint.com/sites/risk/Shared%20Documents/plan.docx",
        "https://intranet/doc?id=1#section",
        "HTTPS://example.com:8443/path",
    ],
)
def test_valid_https_urls(url: str) -> None:
    assert url_issue(url) is None


@pytest.mark.parametrize(
    "url",
    [
        "",
        "http://example.com/doc",
        "javascript:alert(1)",
        "data:text/html,hello",
        "file:///etc/passwd",
        "//example.com/doc",
        "https://",
        "https://user:secret@example.com/doc",
        "https://example.com/a b",
        "https://example.com/\x00",
        "https://example.com:99999/doc",
        "https://example.com/" + "a" * MAX_URL_LENGTH,
    ],
)
def test_invalid_urls_are_rejected(url: str) -> None:
    """DOC-002/Gate E: kun eksterne HTTPS-links; aldrig credentials eller andre skemaer."""
    assert url_issue(url) is not None
