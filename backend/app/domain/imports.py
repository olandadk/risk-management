"""Excel-import: skabelon, normalisering og rækkevalidering (01 §17, IMP-002–IMP-017; F9-*).

Ren domænelogik uden I/O. Parseren (infrastructure.excel) leverer råceller; her afgøres
blokerende fejl (`ERROR`), advarsler (`WARNING`) og kladderegel (IMP-004, F9-09).
Produktejerafgørelser 2026-12-13: F9-01 (standardbegrundelse), F9-02 (importerbare statusser),
F9-03 (den, der importerer, er ansvarlig) og F9-04 (Target kobles til risikoens handlinger).
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from typing import Any

SHEET_RISKS = "Risks"
SHEET_ACTIONS = "Mitigating Actions"

# F9-01: standardbegrundelse for importerede vurderinger (godkendt afvigelse fra 05 UX-014).
IMPORT_RATIONALE = "Importeret fra Excel / Imported from Excel"

TITLE_MAX_LENGTH = 300  # 04 RiskCreate.title
TEXT_MAX_LENGTH = 10_000  # forsvar mod enorme celler; længere tekst afvises


class Severity(StrEnum):
    WARNING = "WARNING"
    ERROR = "ERROR"


class IssueCode(StrEnum):
    MISSING_SHEET = "MISSING_SHEET"
    MISSING_COLUMN = "MISSING_COLUMN"
    DUPLICATE_COLUMN = "DUPLICATE_COLUMN"
    UNKNOWN_COLUMN = "UNKNOWN_COLUMN"
    RESPONSIBLE_IGNORED = "RESPONSIBLE_IGNORED"
    NO_ROWS = "NO_ROWS"
    TOO_MANY_ROWS = "TOO_MANY_ROWS"
    FORMULA_NOT_ALLOWED = "FORMULA_NOT_ALLOWED"
    REQUIRED = "REQUIRED"
    TOO_LONG = "TOO_LONG"
    INVALID_NUMBER = "INVALID_NUMBER"
    INVALID_DATE = "INVALID_DATE"
    INVALID_STATUS = "INVALID_STATUS"
    STATUS_NOT_IMPORTABLE = "STATUS_NOT_IMPORTABLE"
    INCOMPLETE_RATING = "INCOMPLETE_RATING"
    DUPLICATE_REFERENCE = "DUPLICATE_REFERENCE"
    UNKNOWN_RISK_REFERENCE = "UNKNOWN_RISK_REFERENCE"
    TARGET_WITHOUT_ACTIONS = "TARGET_WITHOUT_ACTIONS"
    WILL_BE_DRAFT = "WILL_BE_DRAFT"
    RATING_NOT_SAVED = "RATING_NOT_SAVED"
    UNKNOWN_CATALOG_VALUE = "UNKNOWN_CATALOG_VALUE"
    AMBIGUOUS_CATALOG_VALUE = "AMBIGUOUS_CATALOG_VALUE"
    IMPORTER_NOT_UNIT_MEMBER = "IMPORTER_NOT_UNIT_MEMBER"
    DUPLICATE_FILE = "DUPLICATE_FILE"


@dataclass(frozen=True, slots=True)
class Issue:
    severity: Severity
    code: IssueCode
    message: str
    sheet: str | None = None
    row: int | None = None
    column: str | None = None


# ---------------------------------------------------------------------------- kolonner (F9-05)


@dataclass(frozen=True, slots=True)
class Column:
    key: str
    da: str
    en: str
    required: bool = True  # skal findes som overskrift (ikke: cellen skal være udfyldt)

    def label(self, language: str) -> str:
        return self.da if language == "da" else self.en


RISK_COLUMNS: tuple[Column, ...] = (
    Column("reference", "Importreference", "Import reference"),
    Column("title", "Titel", "Title"),
    Column("objective", "Risk Objective", "Risk Objective"),
    Column("riskEvent", "Risk Event", "Risk Event"),
    Column("cause", "Årsag (Cause)", "Cause"),
    Column("consequence", "Konsekvens (Consequence)", "Consequence"),
    Column("category", "Kategori", "Category"),
    Column("inherentP", "Inherent P", "Inherent P"),
    Column("inherentI", "Inherent I", "Inherent I"),
    Column("residualP", "Residual P", "Residual P"),
    Column("residualI", "Residual I", "Residual I"),
    Column("targetP", "Target P", "Target P", required=False),
    Column("targetI", "Target I", "Target I", required=False),
    Column("status", "Status", "Status"),
    Column("nextReviewDate", "Næste revurdering", "Next review date"),
)

ACTION_COLUMNS: tuple[Column, ...] = (
    Column("reference", "Risikoens importreference", "Risk import reference"),
    Column("description", "Beskrivelse", "Description"),
    Column("deadline", "Deadline", "Deadline"),
    Column("status", "Status", "Status"),
    Column("expectedEffect", "Forventet effekt", "Expected effect"),
)

# F9-03: kolonner for ansvarlig ignoreres (den, der importerer, bliver ansvarlig).
_RESPONSIBLE_HEADERS = frozenset({"ansvarlig", "responsible", "owner", "risikoansvarlig"})


def normalize(value: str) -> str:
    """Samme normalisering som 02 (`lower(btrim())`) plus sammenfoldet whitespace."""
    return re.sub(r"\s+", " ", value).strip().lower()


@dataclass(frozen=True, slots=True)
class HeaderMap:
    positions: Mapping[str, int]  # kolonnenøgle → 0-baseret indeks
    issues: Sequence[Issue]


def map_headers(sheet: str, headers: Sequence[Any], columns: Sequence[Column]) -> HeaderMap:
    """Genkender danske og engelske overskrifter (F9-05). Manglende påkrævet kolonne = ERROR."""
    lookup: dict[str, Column] = {}
    for column in columns:
        lookup[normalize(column.da)] = column
        lookup[normalize(column.en)] = column
        lookup[normalize(column.key)] = column
    positions: dict[str, int] = {}
    issues: list[Issue] = []
    for index, raw in enumerate(headers):
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            continue
        text = normalize(str(raw))
        found = lookup.get(text)
        if found is None:
            if text in _RESPONSIBLE_HEADERS:
                issues.append(
                    Issue(
                        Severity.WARNING,
                        IssueCode.RESPONSIBLE_IGNORED,
                        "The responsible column is ignored; the importing user becomes responsible",
                        sheet,
                        1,
                        str(raw),
                    )
                )
            else:
                issues.append(
                    Issue(
                        Severity.WARNING,
                        IssueCode.UNKNOWN_COLUMN,
                        "Unknown column is ignored",
                        sheet,
                        1,
                        str(raw),
                    )
                )
            continue
        if found.key in positions:
            issues.append(
                Issue(
                    Severity.ERROR,
                    IssueCode.DUPLICATE_COLUMN,
                    "Column appears more than once",
                    sheet,
                    1,
                    str(raw),
                )
            )
            continue
        positions[found.key] = index
    for column in columns:
        if column.required and column.key not in positions:
            issues.append(
                Issue(
                    Severity.ERROR,
                    IssueCode.MISSING_COLUMN,
                    "Required column is missing",
                    sheet,
                    1,
                    column.en,
                )
            )
    return HeaderMap(positions, issues)


# ---------------------------------------------------------------------------- celleværdier


class Formula:
    """Markør for en formelcelle; formler udføres aldrig (02 import_staging_rows, F9-06)."""

    __slots__ = ()


FORMULA = Formula()

RISK_STATUS_VALUES: Mapping[str, str] = {
    **{s.lower(): s for s in ("OPEN", "MITIGATING", "ACCEPTED", "CLOSED", "DRAFT")},
    "åben": "OPEN",
    "lukket": "CLOSED",
    "kladde": "DRAFT",
}
IMPORTABLE_RISK_STATUSES = frozenset({"OPEN", "MITIGATING", "ACCEPTED"})  # F9-02

ACTION_STATUS_VALUES: Mapping[str, str] = {
    **{s.lower(): s for s in ("NOT_STARTED", "IN_PROGRESS", "COMPLETED", "CANCELLED")},
    "not started": "NOT_STARTED",
    "in progress": "IN_PROGRESS",
    "ikke startet": "NOT_STARTED",
    "i gang": "IN_PROGRESS",
    "afsluttet": "COMPLETED",
    "aflyst": "CANCELLED",
}


@dataclass(slots=True)
class RowContext:
    sheet: str
    row: int
    issues: list[Issue] = field(default_factory=list)

    def error(self, code: IssueCode, message: str, column: str | None = None) -> None:
        self.issues.append(Issue(Severity.ERROR, code, message, self.sheet, self.row, column))

    def warning(self, code: IssueCode, message: str, column: str | None = None) -> None:
        self.issues.append(Issue(Severity.WARNING, code, message, self.sheet, self.row, column))

    @property
    def has_errors(self) -> bool:
        return any(i.severity is Severity.ERROR for i in self.issues)

    def has_errors_for(self, column: str) -> bool:
        return any(i.severity is Severity.ERROR and i.column == column for i in self.issues)


def is_blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _text(ctx: RowContext, value: Any, column: str, *, max_length: int) -> str | None:
    if isinstance(value, Formula):
        ctx.error(IssueCode.FORMULA_NOT_ALLOWED, "Formulas are not allowed", column)
        return None
    if is_blank(value):
        return None
    if isinstance(value, datetime | date):
        text = value.isoformat()
    elif isinstance(value, float) and value.is_integer():
        text = str(int(value))
    else:
        text = str(value)
    text = text.strip()
    if len(text) > max_length:
        ctx.error(IssueCode.TOO_LONG, f"Text is longer than {max_length} characters", column)
        return None
    return text


def _level(ctx: RowContext, value: Any, column: str) -> int | None:
    if isinstance(value, Formula):
        ctx.error(IssueCode.FORMULA_NOT_ALLOWED, "Formulas are not allowed", column)
        return None
    if is_blank(value):
        return None
    number: float
    if isinstance(value, bool):
        number = -1
    elif isinstance(value, int | float):
        number = float(value)
    else:
        try:
            number = float(str(value).strip().replace(",", "."))
        except ValueError:
            number = -1
    if not number.is_integer() or not 1 <= number <= 5:
        ctx.error(IssueCode.INVALID_NUMBER, "Must be a whole number from 1 to 5", column)
        return None
    return int(number)


def _date(ctx: RowContext, value: Any, column: str) -> date | None:
    if isinstance(value, Formula):
        ctx.error(IssueCode.FORMULA_NOT_ALLOWED, "Formulas are not allowed", column)
        return None
    if is_blank(value):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError:
        ctx.error(IssueCode.INVALID_DATE, "Must be a date (YYYY-MM-DD)", column)
        return None


def _status(
    ctx: RowContext, value: Any, column: str, values: Mapping[str, str]
) -> tuple[bool, str | None]:
    """(gyldig, normaliseret status). Tom = (True, None)."""
    text = _text(ctx, value, column, max_length=100)
    if text is None:
        return not ctx.has_errors, None
    status = values.get(normalize(text).replace("-", "_"))
    if status is None:
        status = values.get(normalize(text))
    if status is None:
        ctx.error(IssueCode.INVALID_STATUS, "Unknown status", column)
        return False, None
    return True, status


# ---------------------------------------------------------------------------- rækker


@dataclass(frozen=True, slots=True)
class Rating:
    probability: int
    impact: int

    @property
    def score(self) -> int:
        return self.probability * self.impact

    def to_json(self) -> dict[str, int]:
        return {"probability": self.probability, "impact": self.impact}


@dataclass(frozen=True, slots=True)
class RiskRow:
    row: int
    reference: str | None
    title: str
    risk_event: str
    cause: str | None
    consequence: str | None
    objective: str | None
    category: str | None
    inherent: Rating | None
    residual: Rating | None
    target: Rating | None
    status: str | None  # OPEN/MITIGATING/ACCEPTED/DRAFT eller None (= OPEN, hvis aktiverbar)
    next_review_date: date | None

    @property
    def missing_activation(self) -> list[str]:
        """IMP-004/F9-09: felter, der mangler for aktivering (01 §6.3)."""
        missing = [
            name
            for name, value in (
                ("Risk Objective", self.objective),
                ("Category", self.category),
                ("Cause", self.cause),
                ("Consequence", self.consequence),
            )
            if value is None
        ]
        if self.inherent is None:
            missing.append("Inherent Risk")
        if self.residual is None:
            missing.append("Residual Risk")
        return missing

    @property
    def will_be_draft(self) -> bool:
        return self.status == "DRAFT" or bool(self.missing_activation)

    @property
    def final_status(self) -> str:
        return "DRAFT" if self.will_be_draft else (self.status or "OPEN")

    def to_json(self) -> dict[str, Any]:
        return {
            "reference": self.reference,
            "title": self.title,
            "riskEvent": self.risk_event,
            "cause": self.cause,
            "consequence": self.consequence,
            "objective": self.objective,
            "category": self.category,
            "inherent": self.inherent.to_json() if self.inherent else None,
            "residual": self.residual.to_json() if self.residual else None,
            "target": self.target.to_json() if self.target else None,
            "status": self.status,
            "nextReviewDate": self.next_review_date.isoformat() if self.next_review_date else None,
        }

    @classmethod
    def from_json(cls, row: int, data: Mapping[str, Any]) -> "RiskRow":
        def rating(value: Any) -> Rating | None:
            return Rating(int(value["probability"]), int(value["impact"])) if value else None

        review = data.get("nextReviewDate")
        return cls(
            row=row,
            reference=data.get("reference"),
            title=data["title"],
            risk_event=data["riskEvent"],
            cause=data.get("cause"),
            consequence=data.get("consequence"),
            objective=data.get("objective"),
            category=data.get("category"),
            inherent=rating(data.get("inherent")),
            residual=rating(data.get("residual")),
            target=rating(data.get("target")),
            status=data.get("status"),
            next_review_date=date.fromisoformat(review) if review else None,
        )


@dataclass(frozen=True, slots=True)
class ActionRow:
    row: int
    reference: str
    description: str
    deadline: date
    status: str
    expected_effect: str

    def to_json(self) -> dict[str, Any]:
        return {
            "reference": self.reference,
            "description": self.description,
            "deadline": self.deadline.isoformat(),
            "status": self.status,
            "expectedEffect": self.expected_effect,
        }

    @classmethod
    def from_json(cls, row: int, data: Mapping[str, Any]) -> "ActionRow":
        return cls(
            row=row,
            reference=data["reference"],
            description=data["description"],
            deadline=date.fromisoformat(data["deadline"]),
            status=data["status"],
            expected_effect=data["expectedEffect"],
        )


def _rating(
    ctx: RowContext, cells: Mapping[str, Any], name: str, label: str
) -> tuple[bool, Rating | None]:
    p = _level(ctx, cells.get(f"{name}P"), f"{label} P")
    i = _level(ctx, cells.get(f"{name}I"), f"{label} I")
    p_blank, i_blank = is_blank(cells.get(f"{name}P")), is_blank(cells.get(f"{name}I"))
    if p_blank != i_blank:
        ctx.error(
            IssueCode.INCOMPLETE_RATING,
            f"{label} Risk needs both probability (P) and impact (I)",
            f"{label} {'P' if p_blank else 'I'}",
        )
        return False, None
    if p is None or i is None:
        return p_blank and i_blank, None
    return True, Rating(p, i)


def parse_risk_row(row: int, cells: Mapping[str, Any]) -> tuple[RiskRow | None, list[Issue]]:
    ctx = RowContext(SHEET_RISKS, row)
    reference = _text(ctx, cells.get("reference"), "Import reference", max_length=100)
    title = _text(ctx, cells.get("title"), "Title", max_length=TITLE_MAX_LENGTH)
    risk_event = _text(ctx, cells.get("riskEvent"), "Risk Event", max_length=TEXT_MAX_LENGTH)
    cause = _text(ctx, cells.get("cause"), "Cause", max_length=TEXT_MAX_LENGTH)
    consequence = _text(ctx, cells.get("consequence"), "Consequence", max_length=TEXT_MAX_LENGTH)
    objective = _text(ctx, cells.get("objective"), "Risk Objective", max_length=200)
    category = _text(ctx, cells.get("category"), "Category", max_length=200)
    _, inherent = _rating(ctx, cells, "inherent", "Inherent")
    _, residual = _rating(ctx, cells, "residual", "Residual")
    _, target = _rating(ctx, cells, "target", "Target")
    status_ok, status = _status(ctx, cells.get("status"), "Status", RISK_STATUS_VALUES)
    review = _date(ctx, cells.get("nextReviewDate"), "Next review date")
    # 04 RiskCreate: titel og Risk Event er altid påkrævet – også for en kladde.
    if title is None and not ctx.has_errors_for("Title"):
        ctx.error(IssueCode.REQUIRED, "Title is required", "Title")
    if risk_event is None and not ctx.has_errors_for("Risk Event"):
        ctx.error(IssueCode.REQUIRED, "Risk Event is required", "Risk Event")
    if status_ok and status == "CLOSED":
        ctx.error(
            IssueCode.STATUS_NOT_IMPORTABLE,
            "Closed risks cannot be imported; use Open, Mitigating or Accepted",
            "Status",
        )
    if ctx.has_errors or title is None or risk_event is None:
        return None, ctx.issues
    parsed = RiskRow(
        row=row,
        reference=reference,
        title=title,
        risk_event=risk_event,
        cause=cause,
        consequence=consequence,
        objective=objective,
        category=category,
        inherent=inherent,
        residual=residual,
        target=target,
        status=status,
        next_review_date=review,
    )
    missing = parsed.missing_activation
    if missing:
        ctx.warning(
            IssueCode.WILL_BE_DRAFT,
            "Will be created as a draft; missing: " + ", ".join(missing),
        )
        if inherent is not None or residual is not None or target is not None:
            ctx.warning(
                IssueCode.RATING_NOT_SAVED,
                "Ratings are not saved for a draft; Inherent and Residual are both required",
            )
    return parsed, ctx.issues


def parse_action_row(row: int, cells: Mapping[str, Any]) -> tuple[ActionRow | None, list[Issue]]:
    ctx = RowContext(SHEET_ACTIONS, row)
    reference = _text(ctx, cells.get("reference"), "Risk import reference", max_length=100)
    description = _text(ctx, cells.get("description"), "Description", max_length=TEXT_MAX_LENGTH)
    deadline = _date(ctx, cells.get("deadline"), "Deadline")
    status_ok, status = _status(ctx, cells.get("status"), "Status", ACTION_STATUS_VALUES)
    effect = _text(ctx, cells.get("expectedEffect"), "Expected effect", max_length=TEXT_MAX_LENGTH)
    for value, label in (
        (reference, "Risk import reference"),
        (description, "Description"),
        (deadline, "Deadline"),
        (effect, "Expected effect"),
    ):
        if value is None and not ctx.has_errors_for(label):
            ctx.error(IssueCode.REQUIRED, f"{label} is required", label)
    if ctx.has_errors or not status_ok:
        return None, ctx.issues
    assert reference is not None and description is not None  # noqa: S101 – kontrolleret ovenfor
    assert deadline is not None and effect is not None  # noqa: S101
    return (
        ActionRow(row, reference, description, deadline, status or "NOT_STARTED", effect),
        ctx.issues,
    )


# ---------------------------------------------------------------------------- tværgående


@dataclass(frozen=True, slots=True)
class ParsedWorkbook:
    risks: Sequence[RiskRow]
    actions: Sequence[ActionRow]
    issues: Sequence[Issue]


def cross_validate(
    risks: Sequence[RiskRow], actions: Sequence[ActionRow]
) -> tuple[list[ActionRow], list[Issue]]:
    """Referencer (IMP-002) og F9-04 (Target kræver ikke-aflyste handlinger for risikoen)."""
    issues: list[Issue] = []
    seen: dict[str, int] = {}
    for risk in risks:
        if risk.reference is None:
            continue
        key = normalize(risk.reference)
        if key in seen:
            issues.append(
                Issue(
                    Severity.ERROR,
                    IssueCode.DUPLICATE_REFERENCE,
                    f"Import reference is also used in row {seen[key]}",
                    SHEET_RISKS,
                    risk.row,
                    "Import reference",
                )
            )
        else:
            seen[key] = risk.row
    valid_actions: list[ActionRow] = []
    for action in actions:
        if normalize(action.reference) not in seen:
            issues.append(
                Issue(
                    Severity.ERROR,
                    IssueCode.UNKNOWN_RISK_REFERENCE,
                    "No risk in the Risks sheet has this import reference",
                    SHEET_ACTIONS,
                    action.row,
                    "Risk import reference",
                )
            )
        else:
            valid_actions.append(action)
    for risk in risks:
        if risk.target is None or risk.will_be_draft:
            continue
        if not target_actions(risk, valid_actions):
            issues.append(
                Issue(
                    Severity.ERROR,
                    IssueCode.TARGET_WITHOUT_ACTIONS,
                    "Target Risk requires at least one non-cancelled action for the risk",
                    SHEET_RISKS,
                    risk.row,
                    "Target P",
                )
            )
    return valid_actions, issues


def actions_for(risk: RiskRow, actions: Iterable[ActionRow]) -> list[ActionRow]:
    if risk.reference is None:
        return []
    key = normalize(risk.reference)
    return [a for a in actions if normalize(a.reference) == key]


def target_actions(risk: RiskRow, actions: Iterable[ActionRow]) -> list[ActionRow]:
    """F9-04: Target kobles til alle risikoens importerede, ikke-aflyste handlinger."""
    return [a for a in actions_for(risk, actions) if a.status != "CANCELLED"]


# ---------------------------------------------------------------------------- katalogmatching


class CatalogKind(StrEnum):
    OBJECTIVE = "objective"
    CATEGORY = "category"


@dataclass(frozen=True, slots=True)
class CatalogCandidate:
    id: Any
    name: str
    is_local: bool


@dataclass(frozen=True, slots=True)
class CatalogMatch:
    source_value: str
    candidates: Sequence[CatalogCandidate]

    @property
    def is_unknown(self) -> bool:
        return not self.candidates

    @property
    def is_ambiguous(self) -> bool:
        return len(self.candidates) > 1

    @property
    def needs_resolution(self) -> bool:
        return len(self.candidates) != 1


def match_catalog(
    values: Iterable[str], valid_items: Sequence[CatalogCandidate]
) -> dict[str, CatalogMatch]:
    """IMP-014: case-insensitiv, trimmet match blandt aktive tenant- og enhedsposter (F9-10).

    Nøglen er den normaliserede værdi; `source_value` er den første forekomst i filen.
    """
    index: dict[str, list[CatalogCandidate]] = {}
    for item in valid_items:
        index.setdefault(normalize(item.name), []).append(item)
    result: dict[str, CatalogMatch] = {}
    for value in values:
        key = normalize(value)
        if key and key not in result:
            result[key] = CatalogMatch(value.strip(), tuple(index.get(key, ())))
    return result


def catalog_issues(kind: CatalogKind, matches: Mapping[str, CatalogMatch]) -> list[Issue]:
    label = "Risk Objective" if kind is CatalogKind.OBJECTIVE else "Category"
    issues: list[Issue] = []
    for match in matches.values():
        if match.is_unknown:
            issues.append(
                Issue(
                    Severity.WARNING,
                    IssueCode.UNKNOWN_CATALOG_VALUE,
                    f"Unknown {label} '{match.source_value}': map it to an existing value or "
                    "create it locally for the unit",
                    SHEET_RISKS,
                    None,
                    label,
                )
            )
        elif match.is_ambiguous:
            issues.append(
                Issue(
                    Severity.WARNING,
                    IssueCode.AMBIGUOUS_CATALOG_VALUE,
                    f"{label} '{match.source_value}' matches more than one value: choose one",
                    SHEET_RISKS,
                    None,
                    label,
                )
            )
    return issues


def count_errors(issues: Iterable[Issue]) -> tuple[int, int]:
    errors = warnings = 0
    for issue in issues:
        if issue.severity is Severity.ERROR:
            errors += 1
        else:
            warnings += 1
    return errors, warnings
