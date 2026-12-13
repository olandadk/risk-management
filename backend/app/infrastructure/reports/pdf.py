"""PDF-rapport: Jinja2-HTML renderet af headless Chromium via Playwright (CLAUDE.md §3; F10-03).

Sikkerhed (F10-01, 03 »unsafe external URLs«): JavaScript er slået fra, og alle
netværksforespørgsler afbrydes, så Chromium aldrig henter eksterne ressourcer (heller ikke
tenantlogoet). Al tekst autoescapes.

Fortsættelsessider opstår naturligt: hver risiko starter på en ny side, og indholdet flyder
videre uden afkortning (REP-005); tabelheadere gentages på nye sider.
"""

import asyncio
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape
from playwright.async_api import Route, async_playwright

from app.domain.reports import (
    ASSESSMENT_TYPES,
    LEVELS,
    TEXT_DARK,
    ZONE_COLORS,
    Report,
    ReportRating,
    ReportRisk,
    format_date,
    format_datetime,
    placements,
    rating_line,
    risk_fields,
)

_TEMPLATES = Path(__file__).parent / "templates"
_ENV = Environment(
    loader=FileSystemLoader(_TEMPLATES),
    autoescape=select_autoescape(["html", "j2"], default=True),
    trim_blocks=True,
    lstrip_blocks=True,
)


class ReportRenderTimeoutError(Exception):
    """Renderingen overskred den konfigurerede tidsgrænse (SYNC-004, F10-13)."""


def render_html(report: Report) -> str:
    def fields(risk: ReportRisk) -> list[Any]:
        return risk_fields(report, risk)

    def line(rating: ReportRating) -> str:
        return rating_line(report, rating)

    def fmt_date(value: Any) -> str | None:
        return format_date(value, report.language)

    template = _ENV.get_template("report.html.j2")
    return template.render(
        report=report,
        t=report.text,
        none=report.text("none"),
        levels=LEVELS,
        assessment_types=ASSESSMENT_TYPES,
        zone_colors=dict(ZONE_COLORS),
        placements=placements(report),
        primary=report.branding.primary_color,
        on_primary=report.branding.on_primary,
        dark=TEXT_DARK,
        generated=format_datetime(report.generated_at, report.language),
        markers=report.matrix_markers(),
        zone_counts=report.zone_counts(),
        status_counts=report.status_counts(),
        action_counts=report.action_status_counts(),
        fields=fields,
        rating_line=line,
        fmt_date=fmt_date,
    )


def _footer(report: Report) -> str:
    # Playwright-footeren er isoleret HTML; værdierne escapes via Jinja.
    template = _ENV.from_string(
        '<div style="width:100%;font-size:7pt;color:#627D98;padding:0 14mm;display:flex;'
        'justify-content:space-between;font-family:Arial,sans-serif">'
        "<span>{{ tenant }} · {{ unit }}</span>"
        '<span>{{ page }} <span class="pageNumber"></span>/<span class="totalPages"></span></span>'
        "</div>"
    )
    return template.render(
        tenant=report.branding.tenant_name,
        unit=f"{report.unit.code} {report.unit.name}",
        page=report.text("page"),
    )


async def _block(route: Route) -> None:
    await route.abort()


async def render_pdf(report: Report, *, timeout_seconds: float) -> bytes:
    html = render_html(report)
    try:
        return await asyncio.wait_for(_print(html, _footer(report)), timeout=timeout_seconds)
    except TimeoutError as exc:
        raise ReportRenderTimeoutError() from exc


async def _print(html: str, footer: str) -> bytes:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        try:
            context = await browser.new_context(java_script_enabled=False, offline=True)
            page = await context.new_page()
            await page.route("**/*", _block)
            await page.set_content(html, wait_until="load")
            return await page.pdf(
                format="A4",
                print_background=True,
                display_header_footer=True,
                header_template="<div></div>",
                footer_template=footer,
                margin={"top": "16mm", "bottom": "18mm", "left": "14mm", "right": "14mm"},
                prefer_css_page_size=True,
            )
        finally:
            await browser.close()
