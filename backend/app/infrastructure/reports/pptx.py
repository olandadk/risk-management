"""Redigerbar PowerPoint-rapport via python-pptx (01 §18; F10-08–F10-11).

Al tekst ligger i almindelige tekstbokse og tabeller, så rapporten kan redigeres. Indhold
fordeles af en konservativ layoutmotor: rækkehøjder estimeres ud fra tekstlængde og
kolonnebredde, og når en slide er fuld, fortsætter indholdet på en ny slide med titlen
»… (fortsat)«. En værdi, der er for lang til én slide, deles ved ordgrænser over flere rækker og
slides; delene sammensat giver præcis den oprindelige tekst (REP-005: intet afkortes).
"""

import io
import math
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.slide import Slide
from pptx.util import Emu, Inches, Pt

from app.domain.reports import (
    ASSESSMENT_TYPES,
    LEVELS,
    TEXT_DARK,
    ZONE_COLORS,
    Report,
    ReportRisk,
    format_date,
    format_datetime,
    placements,
    rating_line,
    risk_fields,
)

SLIDE_W = 13.333
SLIDE_H = 7.5
MARGIN = 0.5
CONTENT_W = SLIDE_W - 2 * MARGIN
CONTENT_BOTTOM = 6.85  # tommer; footer ligger under
FOOTER_Y = 7.0

# Konservative skøn (Calibri-gennemsnit ≈ 0,47 em; vi regner med 0,55 em og 10 % luft).
CHAR_EM = 0.55
WRAP_SLACK = 0.9
LINE_FACTOR = 1.2
CELL_PAD_PT = 7.2 + 2.0  # top/bund-margin i celler (0,05" ×2) + sikkerhed
MUTED = "627D98"
FONT = "Arial"  # findes i PowerPoint, Keynote og LibreOffice; fælles layout (UX-023)
BORDER_FILL = "F1F4F8"


def _rgb(hex_color: str) -> RGBColor:
    digits = hex_color.lstrip("#")
    red, green, blue = (int(digits[k : k + 2], 16) for k in (0, 2, 4))
    return RGBColor(red, green, blue)  # type: ignore[no-untyped-call]  # python-pptx-stub


# --------------------------------------------------------------------------- layoutmotor


def chars_per_line(width_in: float, size_pt: float) -> int:
    usable = max(width_in - 0.2, 0.3) * 72  # cellemargin 0,1" i hver side
    return max(8, int(usable / (size_pt * CHAR_EM) * WRAP_SLACK))


def estimate_lines(text: str, cpl: int) -> int:
    return sum(max(1, math.ceil(len(segment) / cpl)) for segment in text.split("\n"))


def text_height_pt(text: str, width_in: float, size_pt: float) -> float:
    return estimate_lines(text, chars_per_line(width_in, size_pt)) * size_pt * LINE_FACTOR


def split_text(text: str, cpl: int, max_lines: int) -> list[str]:
    """Del `text` i bidder på højst `max_lines` estimerede linjer; `"".join(...) == text`."""
    max_lines = max(1, max_lines)
    tokens = [t for t in re.split(r"(\s+)", text) if t]
    chunks: list[str] = []
    current = ""
    for token in tokens:
        candidate = current + token
        if estimate_lines(candidate, cpl) <= max_lines:
            current = candidate
            continue
        if current:
            chunks.append(current)
            current = ""
        # Et enkelt ord/mellemrum, der selv er for langt, deles på tegnniveau.
        while estimate_lines(token, cpl) > max_lines:
            size = cpl * max_lines
            chunks.append(token[:size])
            token = token[size:]
        current = token
    if current or not chunks:
        chunks.append(current)
    return chunks


@dataclass(frozen=True, slots=True)
class Cell:
    text: str
    fill: str | None = None
    color: str | None = None
    bold: bool = False


@dataclass(slots=True)
class Row:
    cells: list[Cell]
    splittable: int | None = None  # index på den celle, der må deles over flere rækker
    continued_label: Callable[[Cell], Cell] | None = None


@dataclass(slots=True)
class TableSpec:
    widths: Sequence[float]  # tommer
    size: float  # skriftstørrelse i pt
    header: list[Cell] | None = None
    rows: list[Row] = field(default_factory=list)

    def row_height(self, row: Row | list[Cell]) -> float:
        cells = row.cells if isinstance(row, Row) else row
        return (
            max(
                text_height_pt(cell.text, width, self.size)
                for cell, width in zip(cells, self.widths, strict=True)
            )
            + CELL_PAD_PT
        )


def paginate(spec: TableSpec, first_capacity_pt: float, capacity_pt: float) -> list[list[Row]]:
    """Fordel rækker på sider (slides); deler en `splittable`-celle, når den ikke kan være der."""
    pages: list[list[Row]] = [[]]
    header = spec.row_height(spec.header) if spec.header else 0.0
    remaining = first_capacity_pt - header
    queue = list(spec.rows)
    while queue:
        row = queue.pop(0)
        height = spec.row_height(row)
        if height <= remaining:
            pages[-1].append(row)
            remaining -= height
            continue
        index = row.splittable
        if index is not None:
            others = max(
                (
                    text_height_pt(c.text, w, spec.size)
                    for j, (c, w) in enumerate(zip(row.cells, spec.widths, strict=True))
                    if j != index
                ),
                default=0.0,
            )
            line_pt = spec.size * LINE_FACTOR
            room = remaining - CELL_PAD_PT
            fit_lines = int(room // line_pt)
            if fit_lines >= 2 and room >= others:
                cpl = chars_per_line(spec.widths[index], spec.size)
                cell = row.cells[index]
                head, *rest = split_text(cell.text, cpl, fit_lines)
                if rest:
                    first = Row(
                        [
                            *row.cells[:index],
                            Cell(head, cell.fill, cell.color, cell.bold),
                            *row.cells[index + 1 :],
                        ],
                    )
                    tail_cells = [
                        row.continued_label(c) if (j != index and row.continued_label) else c
                        for j, c in enumerate(row.cells)
                    ]
                    tail_cells[index] = Cell("".join(rest), cell.fill, cell.color, cell.bold)
                    pages[-1].append(first)
                    queue.insert(0, Row(tail_cells, index, row.continued_label))
                    pages.append([])
                    remaining = capacity_pt - header
                    continue
        if pages[-1]:
            pages.append([])
            remaining = capacity_pt - header
            queue.insert(0, row)
            continue
        # Tom side og rækken passer stadig ikke: del på en hel side, eller placér alene.
        if index is not None:
            cpl = chars_per_line(spec.widths[index], spec.size)
            lines = max(2, int((remaining - CELL_PAD_PT) // (spec.size * LINE_FACTOR)))
            head, *rest = split_text(row.cells[index].text, cpl, lines)
            if rest:
                cell = row.cells[index]
                pages[-1].append(
                    Row(
                        [
                            *row.cells[:index],
                            Cell(head, cell.fill, cell.color, cell.bold),
                            *row.cells[index + 1 :],
                        ]
                    )
                )
                tail_cells = [
                    row.continued_label(c) if (j != index and row.continued_label) else c
                    for j, c in enumerate(row.cells)
                ]
                tail_cells[index] = Cell("".join(rest), cell.fill, cell.color, cell.bold)
                queue.insert(0, Row(tail_cells, index, row.continued_label))
                pages.append([])
                remaining = capacity_pt - header
                continue
        pages[-1].append(row)
        pages.append([])
        remaining = capacity_pt - header
    if len(pages) > 1 and not pages[-1]:
        pages.pop()
    return pages


# --------------------------------------------------------------------------- tegning


class _Deck:
    def __init__(self, report: Report) -> None:
        self.report = report
        self.prs = Presentation()
        self.prs.slide_width = Inches(SLIDE_W)
        self.prs.slide_height = Inches(SLIDE_H)
        self.blank = self.prs.slide_layouts[6]
        self.primary = report.branding.primary_color
        self.on_primary = report.branding.on_primary
        self.count = 0

    def t(self, key: str, **values: object) -> str:
        return self.report.text(key, **values)

    def new_slide(self) -> Slide:
        slide: Slide = self.prs.slides.add_slide(self.blank)
        self.count += 1
        self._text(
            slide,
            MARGIN,
            FOOTER_Y,
            CONTENT_W,
            0.3,
            f"{self.report.branding.tenant_name} · {self.report.unit.code} {self.report.unit.name}"
            f" · {self.t('page')} {self.count}",
            size=9,
            color=MUTED,
        )
        return slide

    def _text(
        self,
        slide: Slide,
        x: float,
        y: float,
        w: float,
        h: float,
        text: str,
        *,
        size: float,
        color: str = TEXT_DARK,
        bold: bool = False,
        align: PP_ALIGN | None = None,
    ) -> None:
        box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        frame = box.text_frame
        frame.word_wrap = True
        frame.auto_size = None
        lines = text.split("\n")
        for index, line in enumerate(lines):
            paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
            if align is not None:
                paragraph.alignment = align
            run = paragraph.add_run()
            run.text = line
            run.font.size = Pt(size)
            run.font.name = FONT
            run.font.bold = bold
            run.font.color.rgb = _rgb(color)

    def title_bar(self, slide: Slide, title: str) -> float:
        """Primærfarvet titelbjælke; højden følger titlens længde. Returnerer indholdets top."""
        size = 20.0
        height_in = max(0.95, (text_height_pt(title, CONTENT_W, size) + 18) / 72)
        bar = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Emu(0), Emu(0), self.prs.slide_width, Inches(height_in)
        )
        bar.fill.solid()
        bar.fill.fore_color.rgb = _rgb(self.primary)
        bar.line.fill.background()
        frame = bar.text_frame
        frame.word_wrap = True
        frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        frame.margin_left = frame.margin_right = Inches(MARGIN)
        lines = title.split("\n")
        for index, line in enumerate(lines):
            paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
            paragraph.alignment = PP_ALIGN.LEFT
            run = paragraph.add_run()
            run.text = line
            run.font.size = Pt(size)
            run.font.name = FONT
            run.font.bold = True
            run.font.color.rgb = _rgb(self.on_primary)
        return height_in + 0.25

    def table(
        self, slide: Slide, top: float, spec: TableSpec, rows: list[Row], left: float = MARGIN
    ) -> float:
        all_rows: list[list[Cell]] = ([spec.header] if spec.header else []) + [
            r.cells for r in rows
        ]
        if not all_rows:
            return top
        heights = [spec.row_height(cells) / 72 for cells in all_rows]
        shape = slide.shapes.add_table(
            len(all_rows),
            len(spec.widths),
            Inches(left),
            Inches(top),
            Inches(sum(spec.widths)),
            Inches(sum(heights)),
        )
        table = shape.table
        table.first_row = spec.header is not None
        for j, width in enumerate(spec.widths):
            table.columns[j].width = Inches(width)
        for i, cells in enumerate(all_rows):
            table.rows[i].height = Emu(int(Inches(heights[i])))
            is_header = spec.header is not None and i == 0
            for j, cell in enumerate(cells):
                target = table.cell(i, j)
                fill = cell.fill or (
                    self.primary if is_header else ("FFFFFF" if i % 2 else BORDER_FILL)
                )
                target.fill.solid()  # type: ignore[no-untyped-call]  # python-pptx-stub
                target.fill.fore_color.rgb = _rgb(fill)
                color = cell.color or (self.on_primary if is_header else TEXT_DARK)
                frame = target.text_frame
                frame.word_wrap = True
                for k, line in enumerate(cell.text.split("\n")):
                    paragraph = (
                        frame.paragraphs[0] if k == 0 else frame.add_paragraph()  # type: ignore[no-untyped-call]
                    )
                    run = paragraph.add_run()
                    run.text = line
                    run.font.size = Pt(spec.size)
                    run.font.name = FONT
                    run.font.bold = cell.bold or is_header
                    run.font.color.rgb = _rgb(color)
        return top + sum(heights) + 0.2

    def paged_table(self, title: str, spec: TableSpec) -> None:
        """Tabel over så mange slides som nødvendigt; titlen markeres »(fortsat)«."""
        first_top = self._title_top(title)
        capacity_first = (CONTENT_BOTTOM - first_top) * 72
        later_top = self._title_top(f"{title} {self.t('continued')}")
        capacity_later = (CONTENT_BOTTOM - later_top) * 72
        for index, rows in enumerate(paginate(spec, capacity_first, capacity_later)):
            slide = self.new_slide()
            heading = title if index == 0 else f"{title} {self.t('continued')}"
            top = self.title_bar(slide, heading)
            self.table(slide, top, spec, rows)

    def _title_top(self, title: str) -> float:
        return max(0.95, (text_height_pt(title, CONTENT_W, 20.0) + 18) / 72) + 0.25


def _zone_cell(report: Report, zone: str, text: str) -> Cell:
    fill, color = ZONE_COLORS[zone]
    return Cell(text, fill=fill, color=color, bold=True)


def _cover(deck: _Deck) -> None:
    report = deck.report
    slide = deck.new_slide()
    band = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Emu(0), Emu(0), deck.prs.slide_width, Inches(4.6)
    )
    band.fill.solid()
    band.fill.fore_color.rgb = _rgb(deck.primary)
    band.line.fill.background()
    deck._text(
        slide,
        MARGIN,
        1.0,
        CONTENT_W,
        0.5,
        report.branding.tenant_name,
        size=16,
        color=deck.on_primary,
        bold=True,
    )
    deck._text(
        slide,
        MARGIN,
        1.6,
        CONTENT_W,
        1.0,
        deck.t("report_title"),
        size=40,
        color=deck.on_primary,
        bold=True,
    )
    unit = f"{deck.t('unit_type.' + report.unit.unit_type)} {report.unit.code} · {report.unit.name}"
    deck._text(slide, MARGIN, 2.8, CONTENT_W, 1.6, unit, size=22, color=deck.on_primary, bold=True)
    meta = "\n".join(
        [
            deck.t("generated", when=format_datetime(report.generated_at, report.language)),
            deck.t("risk_count", count=len(report.risks)),
            deck.t("scope"),
        ]
    )
    deck._text(slide, MARGIN, 4.9, CONTENT_W, 1.8, meta, size=14)


def _overview(deck: _Deck) -> None:
    report = deck.report
    slide = deck.new_slide()
    top = deck.title_bar(slide, f"{deck.t('part1')}\n{deck.t('matrix')}")
    deck._text(
        slide,
        MARGIN,
        top - 0.15,
        CONTENT_W,
        0.35,
        deck.t("matrix_note", version=report.matrix.version_no),
        size=10,
        color=MUTED,
    )
    markers = report.matrix_markers()
    label_w, cell_w = 1.7, 1.06
    header = [
        Cell(f"{deck.t('probability')} ↓ / {deck.t('impact')} →", fill=BORDER_FILL, color=TEXT_DARK)
    ] + [
        Cell(f"{i} · {report.matrix.impact_labels[i]}", fill=BORDER_FILL, color=TEXT_DARK)
        for i in LEVELS
    ]
    rows = []
    for p in reversed(LEVELS):
        cells = [Cell(f"{p} · {report.matrix.probability_labels[p]}", fill=BORDER_FILL, bold=True)]
        for i in LEVELS:
            zone = report.matrix.zone(p, i)
            count = len(markers.get((p, i), []))
            cells.append(
                _zone_cell(
                    report, zone, f"{p * i} · {deck.t('zone.' + zone)}\n{deck.t('count')}: {count}"
                )
            )
        rows.append(Row(cells))
    matrix = TableSpec([label_w] + [cell_w] * 5, 9, header, rows)
    deck.table(slide, top + 0.25, matrix, matrix.rows)

    left = MARGIN + label_w + cell_w * 5 + 0.35
    width = SLIDE_W - MARGIN - left
    y = top + 0.25
    for title, values, label in (
        (deck.t("zone_distribution"), report.zone_counts(), "zone."),
        (deck.t("status_distribution"), report.status_counts(), "status."),
        (deck.t("action_distribution"), report.action_status_counts(), "action_status."),
    ):
        spec = TableSpec([width - 0.9, 0.9], 9, [Cell(title), Cell(deck.t("count"))])
        for key, count in values.items():
            first = (
                _zone_cell(report, key, deck.t(label + key))
                if label == "zone."
                else Cell(deck.t(label + key))
            )
            spec.rows.append(Row([first, Cell(str(count))]))
        y = deck.table(slide, y, spec, spec.rows, left=left)


def _placements(deck: _Deck) -> None:
    items = placements(deck.report)
    if not items:
        return
    spec = TableSpec(
        [3.2, CONTENT_W - 3.2], 10, [Cell(deck.t("placement.cell")), Cell(deck.t("col.risk_id"))]
    )
    for place in items:
        fill, color = ZONE_COLORS[place.zone]
        spec.rows.append(
            Row(
                [
                    Cell(place.label, fill=fill, color=color, bold=True),
                    Cell(", ".join(place.risk_ids)),
                ],
                splittable=1,
            )
        )
    deck.paged_table(deck.t("placement"), spec)


def _register(deck: _Deck) -> None:
    report = deck.report
    none = deck.t("none")
    widths = [1.1, 2.9, 1.05, 1.5, 1.5, 0.98, 0.98, 0.98, 1.06]  # 12,05" < indholdsbredden
    header = [
        Cell(deck.t(key))
        for key in (
            "col.risk_id",
            "col.title",
            "col.status",
            "col.category",
            "col.owner",
            "col.inherent",
            "col.residual",
            "col.target",
            "col.next_review",
        )
    ]
    spec = TableSpec(widths, 9, header)
    for risk in report.risks:
        cells = [
            Cell(risk.business_id, bold=True),
            Cell(risk.title),
            Cell(deck.t("status." + risk.status)),
            Cell(risk.category or none),
            Cell(risk.owner or none),
        ]
        for assessment_type in ASSESSMENT_TYPES:
            rating = risk.rating(assessment_type)
            cells.append(
                _zone_cell(report, rating.zone, f"{rating.score} · {deck.t('zone.' + rating.zone)}")
                if rating
                else Cell(none)
            )
        cells.append(Cell(format_date(risk.next_review_date, report.language) or none))
        spec.rows.append(Row(cells, splittable=1))
    if not spec.rows:
        slide = deck.new_slide()
        top = deck.title_bar(slide, deck.t("register"))
        deck._text(slide, MARGIN, top, CONTENT_W, 0.5, deck.t("no_risks"), size=14)
        return
    deck.paged_table(deck.t("register"), spec)


def _continued(deck: _Deck) -> Callable[[Cell], Cell]:
    suffix = f" {deck.t('continued')}"

    def mark(cell: Cell) -> Cell:
        if cell.text.endswith(suffix):
            return cell
        return Cell(f"{cell.text}{suffix}", cell.fill, cell.color, cell.bold)

    return mark


def _risk(deck: _Deck, risk: ReportRisk) -> None:
    report = deck.report
    none = deck.t("none")
    spec = TableSpec([3.0, CONTENT_W - 3.0], 10)
    mark = _continued(deck)
    for f in risk_fields(report, risk):
        spec.rows.append(
            Row([Cell(f.label, bold=True), Cell(f.value)], splittable=1, continued_label=mark)
        )
    for assessment_type in ASSESSMENT_TYPES:
        rating = risk.rating(assessment_type)
        label = deck.t("type." + assessment_type)
        if rating is None:
            spec.rows.append(Row([Cell(label, bold=True), Cell(deck.t("rating.none"))]))
            continue
        fill, color = ZONE_COLORS[rating.zone]
        spec.rows.append(
            Row(
                [
                    Cell(
                        f"{label}\n{rating_line(report, rating)}", fill=fill, color=color, bold=True
                    ),
                    Cell(f"{deck.t('rating.rationale')}: {rating.rationale}"),
                ],
                splittable=1,
                continued_label=mark,
            )
        )
    if risk.actions:
        for number, action in enumerate(risk.actions, start=1):
            details = (
                f"{action.description}\n"
                f"{deck.t('action.expected_effect')}: {action.expected_effect}\n"
                f"{deck.t('action.responsible')}: {action.responsible or none} · "
                f"{deck.t('action.deadline')}: {format_date(action.deadline, report.language)} · "
                f"{deck.t('action.status')}: {deck.t('action_status.' + action.status)}"
            )
            spec.rows.append(
                Row(
                    [Cell(f"{deck.t('actions')} {number}", bold=True), Cell(details)],
                    splittable=1,
                    continued_label=mark,
                )
            )
    else:
        spec.rows.append(Row([Cell(deck.t("actions"), bold=True), Cell(deck.t("no_actions"))]))
    deck.paged_table(f"{risk.business_id} · {risk.title}", spec)


def render_pptx(report: Report) -> bytes:
    deck = _Deck(report)
    _cover(deck)
    _overview(deck)
    _placements(deck)
    _register(deck)
    if report.risks:
        slide = deck.new_slide()
        deck.title_bar(slide, deck.t("part2"))
        for risk in report.risks:
            _risk(deck, risk)
    buffer = io.BytesIO()
    deck.prs.save(buffer)
    return buffer.getvalue()
