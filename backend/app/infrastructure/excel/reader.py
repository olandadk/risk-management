"""Indlæsning af importfilen med openpyxl (read-only, uden formelberegning; F9-05/F9-06).

`data_only=False`: en formelcelle har typen `f` og markeres som `FORMULA` – den udføres aldrig.
defusedxml er installeret, så openpyxl bruger en sikker XML-parser.
"""

import io
from collections.abc import Sequence
from typing import Any

from openpyxl import load_workbook

from app.domain.imports import (
    ACTION_COLUMNS,
    FORMULA,
    RISK_COLUMNS,
    SHEET_ACTIONS,
    SHEET_RISKS,
    ActionRow,
    Column,
    Issue,
    IssueCode,
    ParsedWorkbook,
    RiskRow,
    Severity,
    cross_validate,
    is_blank,
    map_headers,
    normalize,
    parse_action_row,
    parse_risk_row,
)


def _cell_value(cell: Any) -> Any:
    if getattr(cell, "data_type", None) == "f":
        return FORMULA
    value = cell.value
    if isinstance(value, str) and value.startswith("="):
        return FORMULA
    return value


def _find_sheet(names: Sequence[str], wanted: str) -> str | None:
    target = normalize(wanted)
    return next((name for name in names if normalize(name) == target), None)


def _rows(
    workbook: Any,
    sheet_name: str,
    columns: Sequence[Column],
    max_rows: int,
    issues: list[Issue],
) -> list[tuple[int, dict[str, Any]]]:
    sheet = workbook[sheet_name]
    rows = sheet.iter_rows()
    header_cells = next(rows, None)
    if header_cells is None:
        issues.append(
            Issue(
                Severity.ERROR,
                IssueCode.MISSING_COLUMN,
                "The sheet has no header row",
                sheet_name,
                1,
            )
        )
        return []
    header_map = map_headers(sheet_name, [_cell_value(c) for c in header_cells], columns)
    issues.extend(header_map.issues)
    if any(i.severity is Severity.ERROR for i in header_map.issues):
        return []
    result: list[tuple[int, dict[str, Any]]] = []
    for offset, cells in enumerate(rows, start=2):
        values = [_cell_value(c) for c in cells]
        mapped = {
            key: values[index] if index < len(values) else None
            for key, index in header_map.positions.items()
        }
        if all(is_blank(v) for v in mapped.values()):
            continue
        if len(result) >= max_rows:
            issues.append(
                Issue(
                    Severity.ERROR,
                    IssueCode.TOO_MANY_ROWS,
                    f"The sheet has more than {max_rows} rows",
                    sheet_name,
                    offset,
                )
            )
            break
        result.append((offset, mapped))
    return result


def parse_workbook(data: bytes, *, max_risks: int, max_actions: int) -> ParsedWorkbook:
    """IMP-002: struktur, datatyper, værdier og relationer. Kun ERROR blokerer (IMP-003)."""
    workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=False, keep_links=False)
    try:
        issues: list[Issue] = []
        risks_name = _find_sheet(workbook.sheetnames, SHEET_RISKS)
        actions_name = _find_sheet(workbook.sheetnames, SHEET_ACTIONS)
        for wanted, found in ((SHEET_RISKS, risks_name), (SHEET_ACTIONS, actions_name)):
            if found is None:
                issues.append(
                    Issue(
                        Severity.ERROR,
                        IssueCode.MISSING_SHEET,
                        f"Sheet '{wanted}' is missing",
                        wanted,
                    )
                )
        risks: list[RiskRow] = []
        actions: list[ActionRow] = []
        if risks_name is not None:
            for row, cells in _rows(workbook, risks_name, RISK_COLUMNS, max_risks, issues):
                parsed, row_issues = parse_risk_row(row, cells)
                issues.extend(row_issues)
                if parsed is not None:
                    risks.append(parsed)
        if actions_name is not None:
            for row, cells in _rows(workbook, actions_name, ACTION_COLUMNS, max_actions, issues):
                parsed_action, row_issues = parse_action_row(row, cells)
                issues.extend(row_issues)
                if parsed_action is not None:
                    actions.append(parsed_action)
    finally:
        workbook.close()
    if (
        risks_name is not None
        and not risks
        and not any(i.severity is Severity.ERROR for i in issues)
    ):
        issues.append(
            Issue(
                Severity.ERROR, IssueCode.NO_ROWS, "The Risks sheet contains no risks", SHEET_RISKS
            )
        )
    valid_actions, cross_issues = cross_validate(risks, actions)
    issues.extend(cross_issues)
    return ParsedWorkbook(risks, valid_actions, issues)
