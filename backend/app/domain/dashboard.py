"""Rene regler for dashboard og auditvisning (06 §6 Fase 8; CR-2026-12-13-fase8-dashboard-audit).

Ingen I/O. Datagrundlaget (ejede, aktiverede, ikke-slettede risici) håndhæves i repository'et;
her ligger klassifikation, sortering, nul-udfyldning og maskering.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, TypeVar

from app.domain.errors import RequestValidationFailedError

T = TypeVar("T")

# F8-02/F8-03/F8-04: faste rækkefølger med nul-udfyldning (stabile diagrammer).
RISK_STATUS_ORDER = ("OPEN", "MITIGATING", "ACCEPTED", "CLOSED")
ACTION_STATUS_ORDER = ("NOT_STARTED", "IN_PROGRESS", "COMPLETED", "CANCELLED")
COLOR_ORDER = ("GREEN", "YELLOW", "ORANGE", "RED")


def fill_counts(order: Sequence[str], counts: Mapping[str, int]) -> list[tuple[str, int]]:
    """Alle kendte værdier i fast rækkefølge, også med 0."""
    return [(key, int(counts.get(key, 0))) for key in order]


@dataclass(frozen=True, slots=True)
class DueCounts:
    overdue: int
    upcoming: int


def is_overdue(due: date, today: date) -> bool:
    """F8-05: overskredet = dato før i dag (UTC)."""
    return due < today


def due_counts(dates: Iterable[date], today: date) -> DueCounts:
    """F8-05/F8-06: »kommende« = alle datoer fra og med i dag (produktejer 2026-12-13)."""
    overdue = upcoming = 0
    for due in dates:
        if is_overdue(due, today):
            overdue += 1
        else:
            upcoming += 1
    return DueCounts(overdue=overdue, upcoming=upcoming)


def due_sort_key(due: date, today: date, *tiebreak: Any) -> tuple[Any, ...]:
    """F8-07 (05 §7.4): overskredne først, derefter nærmeste dato, derefter stabil nøgle."""
    return (0 if is_overdue(due, today) else 1, due, *tiebreak)


# F8-09: forsvar i dybden – følsomme nøgler i før-/efterværdier vises aldrig.
_SENSITIVE_PARTS = ("token", "secret", "password", "authorization", "credential", "api_key")
MASK = "***"


def _sensitive(key: str) -> bool:
    lowered = key.lower().replace("-", "_")
    return any(part in lowered for part in _SENSITIVE_PARTS)


def mask_sensitive(value: Any) -> Any:
    """Maskér rekursivt værdier, hvis nøglenavn er følsomt (06 Fase 8 exit)."""
    if isinstance(value, Mapping):
        return {
            str(k): (MASK if _sensitive(str(k)) else mask_sensitive(v)) for k, v in value.items()
        }
    if isinstance(value, list):
        return [mask_sensitive(item) for item in value]
    return value


def require_audit_range(start: Any, end: Any) -> None:
    """F8-08: `from` inklusiv, `to` eksklusiv; omvendt interval er ugyldigt."""
    if start is not None and end is not None and start > end:
        raise RequestValidationFailedError("query.from", "from must not be later than to")
