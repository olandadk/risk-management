"""Fase 9 – Excel-import: parser, regler og upload-sikkerhed (IMP-002–IMP-017; F9-01–F9-10)."""

import io
import zipfile
from datetime import date
from typing import Any

import pytest
from openpyxl import Workbook, load_workbook

from app.domain.errors import (
    PayloadTooLargeError,
    RequestValidationFailedError,
    UnsupportedMediaTypeError,
)
from app.domain.imports import (
    ACTION_COLUMNS,
    RISK_COLUMNS,
    SHEET_ACTIONS,
    SHEET_RISKS,
    CatalogCandidate,
    IssueCode,
    Severity,
    map_headers,
    match_catalog,
    normalize,
    parse_risk_row,
)
from app.infrastructure.excel.reader import parse_workbook
from app.infrastructure.excel.safety import UploadLimits, check_upload
from app.infrastructure.excel.template import build_template

LIMITS = UploadLimits(
    max_bytes=5 * 1024 * 1024, max_uncompressed_bytes=50 * 1024 * 1024, max_compression_ratio=100
)

FULL_RISK: dict[str, Any] = {
    "reference": "R1",
    "title": "Leverandørsvigt",
    "objective": "Leveret til tiden",
    "riskEvent": "Leverandør leverer ikke",
    "cause": "Én leverandør",
    "consequence": "Forsinkelse",
    "category": "Leverandør",
    "inherentP": 4,
    "inherentI": 5,
    "residualP": 3,
    "residualI": 4,
    "targetP": None,
    "targetI": None,
    "status": "Mitigating",
    "nextReviewDate": date(2027, 3, 1),
}
ACTION: dict[str, Any] = {
    "reference": "R1",
    "description": "Kvalificér ny leverandør",
    "deadline": date(2027, 2, 1),
    "status": "In Progress",
    "expectedEffect": "Lavere sandsynlighed",
}


def workbook_bytes(
    risks: list[dict[str, Any]],
    actions: list[dict[str, Any]] | None = None,
    *,
    language: str = "en",
    sheets: tuple[str, ...] = (SHEET_RISKS, SHEET_ACTIONS),
    extra_risk_header: str | None = None,
) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)  # type: ignore[arg-type]
    if SHEET_RISKS in sheets:
        ws = wb.create_sheet(SHEET_RISKS)
        headers = [c.label(language) for c in RISK_COLUMNS]
        if extra_risk_header:
            headers.append(extra_risk_header)
        ws.append(headers)
        for risk in risks:
            ws.append([risk.get(c.key) for c in RISK_COLUMNS])
    if SHEET_ACTIONS in sheets:
        ws = wb.create_sheet(SHEET_ACTIONS)
        ws.append([c.label(language) for c in ACTION_COLUMNS])
        for action in actions or []:
            ws.append([action.get(c.key) for c in ACTION_COLUMNS])
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def parse(data: bytes) -> Any:
    return parse_workbook(data, max_risks=1000, max_actions=5000)


def codes(issues: Any, severity: Severity | None = None) -> set[IssueCode]:
    return {i.code for i in issues if severity is None or i.severity is severity}


# ---------------------------------------------------------------------------- skabelon


@pytest.mark.parametrize("language", ["da", "en"])
def test_template_has_required_sheets_and_localized_headers(language: str) -> None:
    """01 §17.1, F9-05: arkene Risks og Mitigating Actions; ingen ansvarlig-kolonne (F9-03)."""
    data = build_template(language)
    check_upload("t.xlsx", None, data, LIMITS)
    wb = load_workbook(io.BytesIO(data))
    assert SHEET_RISKS in wb.sheetnames and SHEET_ACTIONS in wb.sheetnames
    headers = [c.value for c in wb[SHEET_RISKS][1]]
    assert headers == [c.label(language) for c in RISK_COLUMNS]
    assert not any(
        "ansvarlig" in str(h).lower() or "responsible" in str(h).lower() for h in headers
    )
    # En tom skabelon kan indlæses, men har ingen risici (blokerende NO_ROWS).
    assert IssueCode.NO_ROWS in codes(parse(data).issues, Severity.ERROR)


def test_headers_are_recognized_in_both_languages() -> None:
    da = map_headers(SHEET_RISKS, [c.da for c in RISK_COLUMNS], RISK_COLUMNS)
    en = map_headers(SHEET_RISKS, [c.en.upper() for c in RISK_COLUMNS], RISK_COLUMNS)
    assert set(da.positions) == set(en.positions) == {c.key for c in RISK_COLUMNS}
    assert not da.issues and not en.issues


def test_missing_required_column_and_responsible_column() -> None:
    headers = [c.en for c in RISK_COLUMNS if c.key != "title"] + ["Responsible", "Foo"]
    result = map_headers(SHEET_RISKS, headers, RISK_COLUMNS)
    assert codes(result.issues, Severity.ERROR) == {IssueCode.MISSING_COLUMN}
    assert codes(result.issues, Severity.WARNING) == {
        IssueCode.RESPONSIBLE_IGNORED,
        IssueCode.UNKNOWN_COLUMN,
    }


# ---------------------------------------------------------------------------- rækker


def test_full_row_is_activatable_with_status() -> None:
    risk, issues = parse_risk_row(2, FULL_RISK)
    assert risk is not None and not issues
    assert not risk.will_be_draft and risk.final_status == "MITIGATING"
    assert risk.residual is not None and risk.residual.score == 12


@pytest.mark.parametrize("missing", ["objective", "category", "cause", "consequence"])
def test_missing_activation_data_gives_draft_not_error(missing: str) -> None:
    """IMP-004/F9-09: kladde med advarsel; status ignoreres."""
    risk, issues = parse_risk_row(2, {**FULL_RISK, missing: "  "})
    assert risk is not None and risk.will_be_draft and risk.final_status == "DRAFT"
    assert codes(issues) == {IssueCode.WILL_BE_DRAFT, IssueCode.RATING_NOT_SAVED}


def test_missing_rating_gives_draft() -> None:
    risk, issues = parse_risk_row(2, {**FULL_RISK, "residualP": None, "residualI": None})
    assert risk is not None and risk.will_be_draft
    assert IssueCode.WILL_BE_DRAFT in codes(issues, Severity.WARNING)


@pytest.mark.parametrize(
    ("override", "code"),
    [
        ({"title": None}, IssueCode.REQUIRED),
        ({"riskEvent": ""}, IssueCode.REQUIRED),
        ({"inherentP": 6}, IssueCode.INVALID_NUMBER),
        ({"inherentP": 2.5}, IssueCode.INVALID_NUMBER),
        ({"inherentP": "x"}, IssueCode.INVALID_NUMBER),
        ({"residualI": None}, IssueCode.INCOMPLETE_RATING),
        ({"status": "Closed"}, IssueCode.STATUS_NOT_IMPORTABLE),
        ({"status": "Lukket"}, IssueCode.STATUS_NOT_IMPORTABLE),
        ({"status": "Done"}, IssueCode.INVALID_STATUS),
        ({"nextReviewDate": "31/12/2027"}, IssueCode.INVALID_DATE),
        ({"title": "x" * 301}, IssueCode.TOO_LONG),
    ],
)
def test_invalid_values_are_blocking_errors(override: dict[str, Any], code: IssueCode) -> None:
    """IMP-002/IMP-003, F9-02."""
    risk, issues = parse_risk_row(2, {**FULL_RISK, **override})
    assert risk is None
    assert code in codes(issues, Severity.ERROR)


@pytest.mark.parametrize("value", ["open", " OPEN ", "Åben"])
def test_status_values_are_case_insensitive(value: str) -> None:
    risk, _ = parse_risk_row(2, {**FULL_RISK, "status": value})
    assert risk is not None and risk.final_status == "OPEN"


def test_blank_status_means_open() -> None:
    risk, _ = parse_risk_row(2, {**FULL_RISK, "status": None})
    assert risk is not None and risk.final_status == "OPEN"


# ---------------------------------------------------------------------------- arbejdsbog


def test_workbook_parses_risks_actions_and_links_target() -> None:
    """F9-04: Target kræver ≥1 ikke-aflyst handling for samme risiko."""
    data = workbook_bytes(
        [{**FULL_RISK, "targetP": 2, "targetI": 2}, {**FULL_RISK, "reference": "R2"}],
        [ACTION, {**ACTION, "status": "Cancelled"}],
    )
    result = parse(data)
    assert len(result.risks) == 2 and len(result.actions) == 2
    assert not codes(result.issues, Severity.ERROR)


def test_target_without_open_actions_is_blocking() -> None:
    data = workbook_bytes(
        [{**FULL_RISK, "targetP": 2, "targetI": 2}], [{**ACTION, "status": "Cancelled"}]
    )
    assert IssueCode.TARGET_WITHOUT_ACTIONS in codes(parse(data).issues, Severity.ERROR)


def test_reference_errors_are_blocking() -> None:
    data = workbook_bytes(
        [FULL_RISK, {**FULL_RISK, "reference": " r1 "}], [{**ACTION, "reference": "R9"}]
    )
    found = codes(parse(data).issues, Severity.ERROR)
    assert {IssueCode.DUPLICATE_REFERENCE, IssueCode.UNKNOWN_RISK_REFERENCE} <= found


def test_missing_sheet_is_blocking() -> None:
    data = workbook_bytes([FULL_RISK], sheets=(SHEET_RISKS,))
    assert IssueCode.MISSING_SHEET in codes(parse(data).issues, Severity.ERROR)


def test_formulas_are_rejected_and_never_evaluated() -> None:
    data = workbook_bytes([{**FULL_RISK, "inherentP": "=1+3", "title": '=HYPERLINK("x")'}])
    result = parse(data)
    assert IssueCode.FORMULA_NOT_ALLOWED in codes(result.issues, Severity.ERROR)
    assert not result.risks


def test_row_limit() -> None:
    data = workbook_bytes([{**FULL_RISK, "reference": f"R{i}"} for i in range(3)])
    result = parse_workbook(data, max_risks=2, max_actions=10)
    assert IssueCode.TOO_MANY_ROWS in codes(result.issues, Severity.ERROR)


def test_blank_rows_are_skipped_and_danish_headers_work() -> None:
    data = workbook_bytes([FULL_RISK, {}, {**FULL_RISK, "reference": "R2"}], language="da")
    result = parse(data)
    assert [r.row for r in result.risks] == [2, 4]


# ---------------------------------------------------------------------------- katalogmatching


def test_catalog_matching_is_case_insensitive_and_detects_ambiguity() -> None:
    """IMP-014/IMP-017, F9-10."""
    items = [
        CatalogCandidate("t1", "Leverandør", False),
        CatalogCandidate("t2", "Økonomi", False),
        CatalogCandidate("l2", " økonomi ", True),
    ]
    result = match_catalog(["  LEVERANDØR", "økonomi", "Ukendt", "ukendt "], items)
    assert not result[normalize("leverandør")].needs_resolution
    assert result["økonomi"].is_ambiguous
    assert result["ukendt"].is_unknown and result["ukendt"].source_value == "Ukendt"
    assert len(result) == 3


# ---------------------------------------------------------------------------- sikkerhed (Gate E)


def test_too_large_file_is_413() -> None:
    with pytest.raises(PayloadTooLargeError):
        check_upload("a.xlsx", None, b"PK\x03\x04" + b"0" * 100, UploadLimits(50, 1000, 100))


@pytest.mark.parametrize(
    ("name", "media", "data"),
    [
        ("a.csv", "text/csv", b"a,b"),
        ("a.xlsx", "text/plain", b"PK\x03\x04"),
        ("a.xlsx", None, b"not a zip"),
        ("a.xlsx", None, b"PK\x03\x04broken"),
    ],
)
def test_non_xlsx_is_415(name: str, media: str | None, data: bytes) -> None:
    with pytest.raises(UnsupportedMediaTypeError):
        check_upload(name, media, data, LIMITS)


def _zip(entries: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def test_macros_are_rejected() -> None:
    data = _zip(
        {
            "[Content_Types].xml": b"<Types/>",
            "xl/workbook.xml": b"<workbook/>",
            "xl/vbaProject.bin": b"\x00",
        }
    )
    with pytest.raises(UnsupportedMediaTypeError):
        check_upload("a.xlsx", None, data, LIMITS)
    macro_type = _zip(
        {
            "[Content_Types].xml": b"<Types>application/vnd.ms-excel.sheet.macroEnabled</Types>",
            "xl/workbook.xml": b"<workbook/>",
        }
    )
    with pytest.raises(UnsupportedMediaTypeError):
        check_upload("a.xlsx", None, macro_type, LIMITS)


def test_zip_bomb_is_rejected() -> None:
    data = _zip(
        {
            "[Content_Types].xml": b"<Types/>",
            "xl/workbook.xml": b"<workbook/>",
            "xl/worksheets/sheet1.xml": b"0" * 5_000_000,
        }
    )
    with pytest.raises(RequestValidationFailedError) as raised:
        check_upload("a.xlsx", None, data, LIMITS)
    assert raised.value.path == "file"
