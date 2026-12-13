"""Fase 8: rene dashboard- og auditregler (CR-2026-12-13-fase8-dashboard-audit)."""

from datetime import UTC, date, datetime

import pytest

from app.domain.dashboard import (
    ACTION_STATUS_ORDER,
    COLOR_ORDER,
    MASK,
    RISK_STATUS_ORDER,
    due_counts,
    due_sort_key,
    fill_counts,
    is_overdue,
    mask_sensitive,
    require_audit_range,
)
from app.domain.errors import RequestValidationFailedError

TODAY = date(2027, 3, 10)


def test_fill_counts_keeps_fixed_order_and_zero_values() -> None:
    """F8-02/F8-03/F8-04: alle kendte værdier, også 0."""
    assert fill_counts(COLOR_ORDER, {"RED": 2}) == [
        ("GREEN", 0),
        ("YELLOW", 0),
        ("ORANGE", 0),
        ("RED", 2),
    ]
    assert [k for k, _ in fill_counts(RISK_STATUS_ORDER, {})] == [
        "OPEN",
        "MITIGATING",
        "ACCEPTED",
        "CLOSED",
    ]
    assert len(fill_counts(ACTION_STATUS_ORDER, {})) == 4


def test_overdue_is_strictly_before_today() -> None:
    assert is_overdue(date(2027, 3, 9), TODAY)
    assert not is_overdue(TODAY, TODAY)


def test_upcoming_means_all_future_dates() -> None:
    """F8-06 (produktejer 2026-12-13): ingen øvre grænse for »kommende«."""
    dates = [date(2026, 1, 1), TODAY, date(2027, 3, 11), date(2099, 12, 31)]
    counts = due_counts(dates, TODAY)
    assert (counts.overdue, counts.upcoming) == (1, 3)


def test_due_sort_puts_overdue_first_then_nearest_date() -> None:
    """05 §7.4: overskredne først, derefter nærmeste dato, derefter Risk ID."""
    items = [
        (date(2027, 4, 1), "ERP-0003"),
        (date(2027, 3, 1), "ERP-0002"),
        (TODAY, "ERP-0005"),
        (date(2027, 2, 1), "ERP-0001"),
        (TODAY, "ERP-0004"),
    ]
    ordered = sorted(items, key=lambda i: due_sort_key(i[0], TODAY, i[1]))
    assert [code for _, code in ordered] == [
        "ERP-0001",
        "ERP-0002",
        "ERP-0004",
        "ERP-0005",
        "ERP-0003",
    ]


def test_mask_sensitive_is_recursive_and_keeps_business_data() -> None:
    """F8-09: følsomme nøgler maskeres; forretningsdata bevares."""
    data = {
        "title": "Leverandør",
        "accessToken": "abc",
        "nested": {"client_secret": "x", "items": [{"Password": "p", "ok": 1}]},
        "api-key": "k",
    }
    assert mask_sensitive(data) == {
        "title": "Leverandør",
        "accessToken": MASK,
        "nested": {"client_secret": MASK, "items": [{"Password": MASK, "ok": 1}]},
        "api-key": MASK,
    }


def test_audit_range_rejects_reversed_interval() -> None:
    start = datetime(2027, 1, 2, tzinfo=UTC)
    end = datetime(2027, 1, 1, tzinfo=UTC)
    require_audit_range(None, end)
    require_audit_range(end, start)
    with pytest.raises(RequestValidationFailedError):
        require_audit_range(start, end)
