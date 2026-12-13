"""Fase 10 – rapportmodel og renderere (01 §18, REP-001–REP-006; F10-02, F10-08–F10-12).

Renderertestene kører rigtig Chromium (Playwright) og python-pptx og kontrollerer på tekstniveau,
at PDF og PPTX har samme risici, og at langt indhold fortsætter uden at blive afkortet (REP-005).
"""

import io
import re
from datetime import UTC, date, datetime
from typing import Any

import pytest
from pptx import Presentation
from pptx.dml.color import RGBColor
from pypdf import PdfReader

from app.domain.reports import (
    LEVELS,
    TEXT_DARK,
    TEXT_LIGHT,
    Report,
    ReportAction,
    ReportBranding,
    ReportFormat,
    ReportMatrix,
    ReportRating,
    ReportRisk,
    ReportUnit,
    content_disposition,
    contrast_text,
    natural_key,
    placements,
    report_file_name,
    risk_fields,
    sort_risks,
)
from app.infrastructure.reports.pdf import render_html, render_pdf
from app.infrastructure.reports.pptx import (
    Cell,
    Row,
    TableSpec,
    chars_per_line,
    paginate,
    render_pptx,
    split_text,
)


def _zone(p: int, i: int) -> str:
    # Kun testdata: matrixcellerne er konfigurerbare i appen og slås altid op (MAT-021).
    score = p * i
    return "GREEN" if score < 5 else "YELLOW" if score < 10 else "ORANGE" if score < 15 else "RED"


MATRIX = ReportMatrix(
    version_no=3,
    probability_labels={level: f"Sandsynlighed {level}" for level in LEVELS},
    impact_labels={level: f"Konsekvens {level}" for level in LEVELS},
    cells={(p, i): _zone(p, i) for p in LEVELS for i in LEVELS},
)


def rating(kind: str, p: int, i: int, rationale: str = "Begrundelse") -> ReportRating:
    return ReportRating(kind, p, i, p * i, _zone(p, i), rationale)


def risk(business_id: str, **overrides: Any) -> ReportRisk:
    values: dict[str, Any] = {
        "business_id": business_id,
        "title": f"Titel {business_id}",
        "status": "OPEN",
        "objective": "Leveret til tiden",
        "risk_event": "Leverandør leverer ikke",
        "cause": "Én leverandør",
        "consequence": "Forsinkelse",
        "category": "Leverandør",
        "parent_category": None,
        "owner": "Ada Admin",
        "ratings": (rating("INHERENT", 4, 5), rating("RESIDUAL", 3, 4)),
        "actions": (
            ReportAction(
                "Kvalificér ny leverandør", "Ada Admin", date(2027, 1, 1), "IN_PROGRESS", "Lavere P"
            ),
        ),
        "last_assessed_at": datetime(2026, 12, 1, 9, 30, tzinfo=UTC),
        "last_assessment_version": 2,
        "last_assessed_by": "Ada Admin",
        "next_review_date": date(2027, 2, 1),
    }
    values.update(overrides)
    return ReportRisk(**values)


def report(risks: list[ReportRisk], *, language: str = "da", color: str = "#1F4E78") -> Report:
    return Report(
        language=language,  # type: ignore[arg-type]
        generated_at=datetime(2026, 12, 13, 12, 0, tzinfo=UTC),
        unit=ReportUnit("PROJECT", "ERP", "Nyt ERP"),
        branding=ReportBranding("Alpha A/S", color),
        matrix=MATRIX,
        risks=sort_risks(risks),
    )


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


LONG = " ".join(f"ord{n:04d}" for n in range(2500))


def pdf_text(data: bytes) -> tuple[int, str]:
    reader = PdfReader(io.BytesIO(data))
    text = "".join(page.extract_text() for page in reader.pages)
    return len(reader.pages), re.sub(r"\s+", " ", text)


def pptx_texts(data: bytes) -> list[list[str]]:
    """Tekst pr. slide (tekstbokse og tabelceller)."""
    slides = []
    for slide in Presentation(io.BytesIO(data)).slides:
        texts = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                texts.append(shape.text_frame.text)
            if shape.has_table:
                texts += [cell.text_frame.text for row in shape.table.rows for cell in row.cells]
        slides.append(texts)
    return slides


# --------------------------------------------------------------------------- model


def test_risks_sort_by_risk_id_numerically() -> None:
    assert [r.business_id for r in sort_risks([risk("R-10"), risk("R-2"), risk("R-1")])] == [
        "R-1",
        "R-2",
        "R-10",
    ]
    assert natural_key("ERP-0002") < natural_key("ERP-0010")


def test_distributions_exclude_closed_from_matrix_and_zones() -> None:
    """DSH-011/REP-002: lukkede tæller i status og handlinger, ikke i matrix/farvefordeling."""
    closed = risk(
        "R-3", status="CLOSED", ratings=(rating("INHERENT", 5, 5), rating("RESIDUAL", 5, 5))
    )
    model = report(
        [
            risk("R-1"),
            risk("R-2", ratings=(rating("INHERENT", 2, 2), rating("RESIDUAL", 1, 2))),
            closed,
        ]
    )
    assert model.matrix_markers() == {(3, 4): ["R-1"], (1, 2): ["R-2"]}
    assert model.zone_counts() == {"GREEN": 1, "YELLOW": 0, "ORANGE": 1, "RED": 0}
    assert model.status_counts() == {"OPEN": 2, "MITIGATING": 0, "ACCEPTED": 0, "CLOSED": 1}
    assert model.action_status_counts()["IN_PROGRESS"] == 3
    assert [p.risk_ids for p in placements(model)] == [("R-1",), ("R-2",)]


def test_fields_follow_section_18_3_and_never_drop_empty_values() -> None:
    model = report([])
    closed = risk(
        "R-1",
        status="CLOSED",
        cause=None,
        parent_category="Indkøb",
        closed_at=datetime(2026, 12, 5, tzinfo=UTC),
        closure_reason="Leverandør skiftet",
    )
    fields = {f.label: f.value for f in risk_fields(model, closed)}
    assert fields["Cause"] == "–"
    assert fields["Overordnet kategori"] == "Indkøb"  # CAT-007
    assert fields["Status"] == "Lukket"
    assert fields["Begrundelse for lukning"] == "Leverandør skiftet"
    assert fields["Seneste vurdering"] == "01-12-2026 09:30 UTC · version 2 · Ada Admin"
    assert fields["Næste revurdering"] == "01-02-2027"


@pytest.mark.parametrize(
    ("color", "expected"),
    [
        ("#1F4E78", TEXT_LIGHT),
        ("#FACC15", TEXT_DARK),
        ("#FFFFFF", TEXT_DARK),
        ("#000000", TEXT_LIGHT),
    ],
)
def test_text_on_primary_color_has_best_contrast(color: str, expected: str) -> None:
    assert contrast_text(color) == expected


def test_file_name_and_content_disposition() -> None:
    """F10-12: sprogafhængigt præfiks, enhedskode, dato; ASCII + UTF-8."""
    on = date(2026, 12, 13)
    assert (
        report_file_name("da", "ERP", on, ReportFormat.PDF, ascii_only=True)
        == "risikorapport-ERP-2026-12-13.pdf"
    )
    assert (
        report_file_name("en", "ERP", on, ReportFormat.PPTX, ascii_only=True)
        == "risk-report-ERP-2026-12-13.pptx"
    )
    header = content_disposition("da", "ØKO/1", on, ReportFormat.PDF)
    assert header.startswith('attachment; filename="risikorapport-OEKO-1-2026-12-13.pdf"')
    assert "filename*=UTF-8''risikorapport-%C3%98KO-1-2026-12-13.pdf" in header


# --------------------------------------------------------------------------- PPTX-layoutmotor


@pytest.mark.parametrize("max_lines", [1, 2, 5, 40])
def test_split_text_never_loses_text(max_lines: int) -> None:
    text = LONG + "\n\n" + "x" * 3000 + " slut"
    chunks = split_text(text, 60, max_lines)
    assert "".join(chunks) == text
    assert len(chunks) > 1


def test_paginate_splits_long_rows_and_keeps_everything() -> None:
    spec = TableSpec([3.0, 9.3], 10)
    spec.rows = [Row([Cell("Cause"), Cell(LONG)], splittable=1), Row([Cell("Kort"), Cell("tekst")])]
    pages = paginate(spec, 300.0, 400.0)
    assert len(pages) > 2
    joined = "".join(
        row.cells[1].text for page in pages for row in page if row.cells[0].text.startswith("Cause")
    )
    assert joined == LONG
    assert pages[-1][-1].cells[0].text == "Kort"
    assert chars_per_line(9.3, 10) > chars_per_line(3.0, 10)


# --------------------------------------------------------------------------- renderere


def test_html_escapes_user_content_and_has_no_external_resources() -> None:
    """F10-01 / 03: brugerindhold escapes; ingen <img>, <script> eller eksterne links."""
    html = render_html(report([risk("R-1", title='<img src="https://evil.example/x.png">')]))
    escaped = "&lt;img src=&#34;https://evil.example/x.png&#34;&gt;"
    assert escaped in html
    markup = html.replace(escaped, "")
    assert "<img" not in markup and "<script" not in markup and "https://" not in markup
    assert "<link" not in markup and "url(" not in markup


@pytest.mark.anyio
async def test_pdf_and_pptx_contain_same_risks_and_full_long_content() -> None:
    """UX-A33/UX-A34, REP-005: samme risikosæt; langt indhold fortsætter uden afkortning."""
    risks = [
        risk("ERP-1"),
        risk(
            "ERP-2",
            status="CLOSED",
            closed_at=datetime(2026, 12, 5, tzinfo=UTC),
            closure_reason="Løst",
        ),
        risk("ERP-10", cause=LONG, ratings=(*risk("x").ratings, rating("TARGET", 1, 2))),
    ]
    model = report(risks)
    pages, pdf = pdf_text(await render_pdf(model, timeout_seconds=60))
    slides = pptx_texts(render_pptx(model))
    pptx = " ".join(" ".join(texts) for texts in slides)
    for business_id in ("ERP-1", "ERP-2", "ERP-10"):
        assert business_id in pdf and business_id in pptx
    words = [f"ord{n:04d}" for n in range(2500)]
    assert all(word in pdf for word in words)
    assert all(word in pptx for word in words)
    assert pages > len(risks) + 2  # forside, overblik, del 2 + fortsættelsessider
    continued = [s for s in slides if any("ERP-10 · Titel ERP-10 (fortsat)" in t for t in s)]
    assert len(continued) >= 2
    for title in (
        "Del 1 – Samlet risikooverblik",
        "Risikoregister",
        "Del 2 – Detaljeret risikogennemgang",
    ):
        assert title in pdf and title in pptx


@pytest.mark.anyio
async def test_language_switches_system_text_not_user_content() -> None:
    """I18N-004: systemtekster følger sproget; brugerindhold oversættes ikke."""
    model = report([risk("ERP-1", title="Leverandørsvigt")], language="en")
    _, pdf = pdf_text(await render_pdf(model, timeout_seconds=60))
    pptx = " ".join(" ".join(t) for t in pptx_texts(render_pptx(model)))
    for text in ("Risk report", "Part 1 – Risk overview", "Leverandørsvigt", "In progress"):
        assert text in pdf and text in pptx
    assert "Risikorapport" not in pdf and "Risikorapport" not in pptx


def test_pptx_uses_primary_color_and_is_editable() -> None:
    """REP-006/F10-11: primærfarve på titelbjælker; tekst i redigerbare tekstbokse/tabeller."""
    deck = Presentation(io.BytesIO(render_pptx(report([risk("ERP-1")], color="#7A1FA2"))))
    fills = {
        str(shape.fill.fore_color.rgb)
        for slide in deck.slides
        for shape in slide.shapes
        if shape.shape_type == 1 and shape.fill.type == 1  # autoshape med solid fyld
    }
    assert "7A1FA2" in fills
    assert any(shape.has_table for slide in deck.slides for shape in slide.shapes)
    assert RGBColor.from_string("7A1FA2") is not None


@pytest.mark.anyio
async def test_empty_unit_gives_valid_report() -> None:
    model = report([])
    _, pdf = pdf_text(await render_pdf(model, timeout_seconds=60))
    assert "Enheden ejer ingen aktiverede risici." in pdf
    assert any(
        "Enheden ejer ingen aktiverede risici." in t
        for s in pptx_texts(render_pptx(model))
        for t in s
    )
