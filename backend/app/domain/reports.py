"""Rapportmodel for PDF og PowerPoint (01 §18; UX-015; CR-2026-12-13-fase10-reports).

Én uforanderlig `Report` bygges af ét databasesnapshot (F10-05) og bruges af begge renderere,
så PDF og PPTX har samme risici, sektioner og rækkefølge (01 §18.1, UX-A33). Modulet er rent:
ingen I/O, kun datatyper, afledte fordelinger, systemtekster (da/en) og hjælpefunktioner.
"""

import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from typing import Literal
from urllib.parse import quote

Language = Literal["da", "en"]

ZONES: tuple[str, ...] = ("GREEN", "YELLOW", "ORANGE", "RED")
RISK_STATUSES: tuple[str, ...] = ("OPEN", "MITIGATING", "ACCEPTED", "CLOSED")
ACTION_STATUSES: tuple[str, ...] = ("NOT_STARTED", "IN_PROGRESS", "COMPLETED", "CANCELLED")
ASSESSMENT_TYPES: tuple[str, ...] = ("INHERENT", "RESIDUAL", "TARGET")
MATRIX_ASSESSMENT_TYPE = "RESIDUAL"  # F10-02
LEVELS: tuple[int, ...] = (1, 2, 3, 4, 5)

# 02 `tenant_branding.primary_color` DEFAULT; bruges, når tenanten ikke har branding.
DEFAULT_PRIMARY_COLOR = "#1F4E78"

# Visningsfarver pr. zone – samme værdier som frontendens zones.css. Zonen selv kommer altid fra
# matrixcellen (MAT-021); her oversættes kun zone → farve, aldrig score → zone.
ZONE_COLORS: Mapping[str, tuple[str, str]] = {
    "GREEN": ("#22C55E", "#0B2A17"),
    "YELLOW": ("#FACC15", "#3A2C00"),
    "ORANGE": ("#F97316", "#2B1300"),
    "RED": ("#DC2626", "#FFFFFF"),
}

TEXT_DARK = "#102A43"
TEXT_LIGHT = "#FFFFFF"


class ReportFormat(StrEnum):
    PDF = "PDF"
    PPTX = "PPTX"


MEDIA_TYPES: Mapping[ReportFormat, str] = {
    ReportFormat.PDF: "application/pdf",
    ReportFormat.PPTX: "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}
EXTENSIONS: Mapping[ReportFormat, str] = {ReportFormat.PDF: "pdf", ReportFormat.PPTX: "pptx"}


# --------------------------------------------------------------------------- model


@dataclass(frozen=True, slots=True)
class ReportRating:
    assessment_type: str  # INHERENT | RESIDUAL | TARGET
    probability: int
    impact: int
    score: int
    zone: str  # aktuel zone i gældende matrix (DSH-010)
    rationale: str


@dataclass(frozen=True, slots=True)
class ReportAction:
    description: str
    responsible: str | None
    deadline: date
    status: str  # ACTION_STATUSES
    expected_effect: str


@dataclass(frozen=True, slots=True)
class ReportRisk:
    business_id: str
    title: str
    status: str  # RISK_STATUSES
    objective: str | None
    risk_event: str | None
    cause: str | None
    consequence: str | None
    category: str | None
    parent_category: str | None
    owner: str | None
    ratings: tuple[ReportRating, ...]
    actions: tuple[ReportAction, ...]
    last_assessed_at: datetime | None
    last_assessment_version: int | None
    last_assessed_by: str | None
    next_review_date: date | None
    closed_at: datetime | None = None
    closure_reason: str | None = None

    def rating(self, assessment_type: str) -> ReportRating | None:
        return next((r for r in self.ratings if r.assessment_type == assessment_type), None)

    @property
    def is_active(self) -> bool:
        """DSH-011: lukkede risici udelades af aktiv matrix og farvefordeling."""
        return self.status != "CLOSED"


@dataclass(frozen=True, slots=True)
class ReportMatrix:
    version_no: int
    probability_labels: Mapping[int, str]
    impact_labels: Mapping[int, str]
    cells: Mapping[tuple[int, int], str]  # (P, I) → zone

    def zone(self, probability: int, impact: int) -> str:
        return self.cells[(probability, impact)]


@dataclass(frozen=True, slots=True)
class ReportUnit:
    unit_type: str  # PROGRAM | PROJECT
    code: str
    name: str


@dataclass(frozen=True, slots=True)
class ReportBranding:
    tenant_name: str
    primary_color: str = DEFAULT_PRIMARY_COLOR

    @property
    def on_primary(self) -> str:
        return contrast_text(self.primary_color)


@dataclass(frozen=True, slots=True)
class Report:
    language: Language
    generated_at: datetime
    unit: ReportUnit
    branding: ReportBranding
    matrix: ReportMatrix
    risks: tuple[ReportRisk, ...] = field(default=())

    def text(self, key: str, **values: object) -> str:
        return TEXTS[self.language][key].format(**values)

    @property
    def active_risks(self) -> tuple[ReportRisk, ...]:
        return tuple(r for r in self.risks if r.is_active)

    def matrix_markers(self) -> dict[tuple[int, int], list[str]]:
        """F10-02/F10-08: aktive risici placeret efter Residual, sorteret efter Risk ID."""
        markers: dict[tuple[int, int], list[str]] = {}
        for risk in self.active_risks:
            rating = risk.rating(MATRIX_ASSESSMENT_TYPE)
            if rating is not None:
                markers.setdefault((rating.probability, rating.impact), []).append(risk.business_id)
        return markers

    def zone_counts(self) -> dict[str, int]:
        counts = dict.fromkeys(ZONES, 0)
        for risk in self.active_risks:
            rating = risk.rating(MATRIX_ASSESSMENT_TYPE)
            if rating is not None:
                counts[rating.zone] += 1
        return counts

    def status_counts(self) -> dict[str, int]:
        counts = dict.fromkeys(RISK_STATUSES, 0)
        for risk in self.risks:
            counts[risk.status] += 1
        return counts

    def action_status_counts(self) -> dict[str, int]:
        """F10-08: handlinger på de rapporterede risici (F8-04-scope), inkl. lukkede risici."""
        counts = dict.fromkeys(ACTION_STATUSES, 0)
        for risk in self.risks:
            for action in risk.actions:
                counts[action.status] += 1
        return counts


# --------------------------------------------------------------------------- hjælpere


def natural_key(value: str) -> tuple[tuple[int, int | str], ...]:
    """Risk ID-sortering, hvor tal sammenlignes numerisk (R-2 før R-10)."""
    return tuple(
        (0, int(part)) if part.isdigit() else (1, part.casefold())
        for part in re.split(r"(\d+)", value)
        if part
    )


def sort_risks(risks: Iterable[ReportRisk]) -> tuple[ReportRisk, ...]:
    return tuple(sorted(risks, key=lambda r: natural_key(r.business_id)))


def _channel(value: int) -> float:
    c = value / 255
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def relative_luminance(hex_color: str) -> float:
    digits = hex_color.lstrip("#")
    r, g, b = (int(digits[i : i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast_ratio(a: str, b: str) -> float:
    la, lb = sorted((relative_luminance(a), relative_luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def contrast_text(background: str) -> str:
    """F10-11: hvid eller mørk tekst, afhængigt af hvad der giver bedst kontrast (WCAG)."""
    light = contrast_ratio(background, TEXT_LIGHT)
    dark = contrast_ratio(background, TEXT_DARK)
    return TEXT_LIGHT if light >= dark else TEXT_DARK


def _ascii_slug(value: str) -> str:
    replaced = value.replace("æ", "ae").replace("Æ", "AE").replace("ø", "oe").replace("Ø", "OE")
    replaced = replaced.replace("å", "aa").replace("Å", "AA")
    normalized = unicodedata.normalize("NFKD", replaced).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", normalized).strip("-")
    return slug or "unit"


def report_file_name(
    language: Language, unit_code: str, on: date, report_format: ReportFormat, *, ascii_only: bool
) -> str:
    """F10-12: `risikorapport-<KODE>-<dato>.<ext>` (da) / `risk-report-…` (en)."""
    prefix = "risikorapport" if language == "da" else "risk-report"
    code = _ascii_slug(unit_code) if ascii_only else re.sub(r'[\\/:*?"<>|\s]+', "-", unit_code)
    return f"{prefix}-{code}-{on.isoformat()}.{EXTENSIONS[report_format]}"


def content_disposition(language: Language, unit_code: str, on: date, fmt: ReportFormat) -> str:
    """`attachment` med ASCII-`filename` og UTF-8-`filename*` (RFC 6266/5987)."""
    plain = report_file_name(language, unit_code, on, fmt, ascii_only=True)
    utf8 = report_file_name(language, unit_code, on, fmt, ascii_only=False)
    return f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quote(utf8, safe='')}"


# --------------------------------------------------------------------------- systemtekster

TEXTS: Mapping[Language, Mapping[str, str]] = {
    "da": {
        "report_title": "Risikorapport",
        "unit_type.PROGRAM": "Program",
        "unit_type.PROJECT": "Projekt",
        "generated": "Genereret {when}",
        "scope": (
            "Omfang: alle aktiverede, ikke-slettede risici, som enheden ejer. Lukkede risici "
            "medtages; kladder udelades. Ingen filtre."
        ),
        "risk_count": "Antal risici: {count}",
        "part1": "Del 1 – Samlet risikooverblik",
        "part2": "Del 2 – Detaljeret risikogennemgang",
        "matrix": "Risikomatrice – Residual Risk",
        "matrix_note": (
            "Aktive risici efter Residual Risk i matrixversion {version}. Lukkede risici indgår "
            "ikke i matricen."
        ),
        "probability": "Sandsynlighed",
        "impact": "Konsekvens",
        "register": "Risikoregister",
        "zone_distribution": "Fordeling på farvezoner (aktive risici, Residual)",
        "status_distribution": "Risikostatus",
        "action_distribution": "Samlet status på handlinger",
        "count": "Antal",
        "placement": "Placering i matricen",
        "placement.cell": "Celle",
        "placement.label": "P {p} × I {i} = {score} · {zone}",
        "no_risks": "Enheden ejer ingen aktiverede risici.",
        "col.risk_id": "Risk ID",
        "col.title": "Titel",
        "col.status": "Status",
        "col.category": "Kategori",
        "col.owner": "Ansvarlig",
        "col.inherent": "Inherent",
        "col.residual": "Residual",
        "col.target": "Target",
        "col.next_review": "Næste revurdering",
        "field.objective": "Risk Objective",
        "field.risk_event": "Risk Event",
        "field.cause": "Cause",
        "field.consequence": "Consequence",
        "field.category": "Kategori",
        "field.parent_category": "Overordnet kategori",
        "field.status": "Status",
        "field.owner": "Ansvarlig",
        "field.closed": "Lukket",
        "field.closure_reason": "Begrundelse for lukning",
        "field.last_assessment": "Seneste vurdering",
        "field.next_review": "Næste revurdering",
        "assessment": "Vurdering",
        "rating.line": "P {p} × I {i} = {score} · {zone}",
        "rating.rationale": "Begrundelse",
        "rating.none": "Ikke angivet",
        "last_assessment.value": "{when} · version {version} · {by}",
        "actions": "Handlinger",
        "action.description": "Beskrivelse",
        "action.responsible": "Ansvarlig",
        "action.deadline": "Deadline",
        "action.status": "Status",
        "action.expected_effect": "Forventet effekt",
        "no_actions": "Ingen handlinger.",
        "continued": "(fortsat)",
        "none": "–",
        "page": "Side",
        "status.OPEN": "Open",
        "status.MITIGATING": "Mitigating",
        "status.ACCEPTED": "Accepted",
        "status.CLOSED": "Lukket",
        "zone.GREEN": "Grøn",
        "zone.YELLOW": "Gul",
        "zone.ORANGE": "Orange",
        "zone.RED": "Rød",
        "action_status.NOT_STARTED": "Ikke startet",
        "action_status.IN_PROGRESS": "I gang",
        "action_status.COMPLETED": "Afsluttet",
        "action_status.CANCELLED": "Aflyst",
        "type.INHERENT": "Inherent Risk",
        "type.RESIDUAL": "Residual Risk",
        "type.TARGET": "Target Risk",
    },
    "en": {
        "report_title": "Risk report",
        "unit_type.PROGRAM": "Programme",
        "unit_type.PROJECT": "Project",
        "generated": "Generated {when}",
        "scope": (
            "Scope: all activated, non-deleted risks owned by the unit. Closed risks are "
            "included; drafts are excluded. No filters."
        ),
        "risk_count": "Number of risks: {count}",
        "part1": "Part 1 – Risk overview",
        "part2": "Part 2 – Detailed risk review",
        "matrix": "Risk matrix – Residual Risk",
        "matrix_note": (
            "Active risks by Residual Risk in matrix version {version}. Closed risks are not "
            "shown in the matrix."
        ),
        "probability": "Probability",
        "impact": "Impact",
        "register": "Risk register",
        "zone_distribution": "Distribution by colour zone (active risks, Residual)",
        "status_distribution": "Risk status",
        "action_distribution": "Overall status of actions",
        "count": "Count",
        "placement": "Placement in the matrix",
        "placement.cell": "Cell",
        "placement.label": "P {p} × I {i} = {score} · {zone}",
        "no_risks": "The unit owns no activated risks.",
        "col.risk_id": "Risk ID",
        "col.title": "Title",
        "col.status": "Status",
        "col.category": "Category",
        "col.owner": "Responsible",
        "col.inherent": "Inherent",
        "col.residual": "Residual",
        "col.target": "Target",
        "col.next_review": "Next review",
        "field.objective": "Risk Objective",
        "field.risk_event": "Risk Event",
        "field.cause": "Cause",
        "field.consequence": "Consequence",
        "field.category": "Category",
        "field.parent_category": "Parent category",
        "field.status": "Status",
        "field.owner": "Responsible",
        "field.closed": "Closed",
        "field.closure_reason": "Reason for closing",
        "field.last_assessment": "Latest assessment",
        "field.next_review": "Next review",
        "assessment": "Assessment",
        "rating.line": "P {p} × I {i} = {score} · {zone}",
        "rating.rationale": "Rationale",
        "rating.none": "Not set",
        "last_assessment.value": "{when} · version {version} · {by}",
        "actions": "Actions",
        "action.description": "Description",
        "action.responsible": "Responsible",
        "action.deadline": "Deadline",
        "action.status": "Status",
        "action.expected_effect": "Expected effect",
        "no_actions": "No actions.",
        "continued": "(continued)",
        "none": "–",
        "page": "Page",
        "status.OPEN": "Open",
        "status.MITIGATING": "Mitigating",
        "status.ACCEPTED": "Accepted",
        "status.CLOSED": "Closed",
        "zone.GREEN": "Green",
        "zone.YELLOW": "Yellow",
        "zone.ORANGE": "Orange",
        "zone.RED": "Red",
        "action_status.NOT_STARTED": "Not started",
        "action_status.IN_PROGRESS": "In progress",
        "action_status.COMPLETED": "Completed",
        "action_status.CANCELLED": "Cancelled",
        "type.INHERENT": "Inherent Risk",
        "type.RESIDUAL": "Residual Risk",
        "type.TARGET": "Target Risk",
    },
}


def format_date(value: date | None, language: Language) -> str | None:
    if value is None:
        return None
    return value.strftime("%d-%m-%Y") if language == "da" else value.isoformat()


def format_datetime(value: datetime | None, language: Language) -> str | None:
    if value is None:
        return None
    return value.strftime("%d-%m-%Y %H:%M UTC" if language == "da" else "%Y-%m-%d %H:%M UTC")


@dataclass(frozen=True, slots=True)
class Field:
    """Et navngivet felt i Del 2 (label + værdi); fælles for PDF og PPTX."""

    label: str
    value: str


def risk_fields(report: Report, risk: ReportRisk) -> list[Field]:
    """01 §18.3 Del 2 i fast rækkefølge; tomme værdier vises som »–«, aldrig udeladt."""
    t = report.text
    none = t("none")
    lang = report.language
    fields = [
        Field(t("field.objective"), risk.objective or none),
        Field(t("field.risk_event"), risk.risk_event or none),
        Field(t("field.cause"), risk.cause or none),
        Field(t("field.consequence"), risk.consequence or none),
        Field(t("field.category"), risk.category or none),
    ]
    if risk.parent_category:
        fields.append(Field(t("field.parent_category"), risk.parent_category))
    fields += [
        Field(t("field.status"), t(f"status.{risk.status}")),
        Field(t("field.owner"), risk.owner or none),
    ]
    if risk.status == "CLOSED":
        fields.append(Field(t("field.closed"), format_datetime(risk.closed_at, lang) or none))
        fields.append(Field(t("field.closure_reason"), risk.closure_reason or none))
    last = (
        t(
            "last_assessment.value",
            when=format_datetime(risk.last_assessed_at, lang),
            version=risk.last_assessment_version,
            by=risk.last_assessed_by or none,
        )
        if risk.last_assessed_at is not None
        else none
    )
    fields += [
        Field(t("field.last_assessment"), last),
        Field(t("field.next_review"), format_date(risk.next_review_date, lang) or none),
    ]
    return fields


@dataclass(frozen=True, slots=True)
class Placement:
    """Én matrixcelle med aktive risici (F10-08): fælles for PDF og PPTX."""

    probability: int
    impact: int
    zone: str
    label: str
    risk_ids: tuple[str, ...]


def placements(report: Report) -> list[Placement]:
    """Celler med risici, højeste score først (P×I, derefter P), Risk ID'er sorteret."""
    markers = report.matrix_markers()
    cells = sorted(markers, key=lambda pi: (pi[0] * pi[1], pi[0]), reverse=True)
    result = []
    for p, i in cells:
        zone = report.matrix.zone(p, i)
        label = report.text(
            "placement.label", p=p, i=i, score=p * i, zone=report.text(f"zone.{zone}")
        )
        result.append(Placement(p, i, zone, label, tuple(markers[(p, i)])))
    return result


def rating_line(report: Report, rating: ReportRating | None) -> str:
    if rating is None:
        return report.text("rating.none")
    return report.text(
        "rating.line",
        p=rating.probability,
        i=rating.impact,
        score=rating.score,
        zone=report.text(f"zone.{rating.zone}"),
    )
