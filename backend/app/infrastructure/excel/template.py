"""Lokaliseret importskabelon (`downloadImportTemplate`; 01 §17.1, F9-05).

Arknavne er altid `Risks` og `Mitigating Actions` (01). Overskrifter følger `language`; parseren
accepterer begge sprog. Skabelonen indeholder ingen eksempeldata (de ville blive importeret) og
ingen ansvarlig-kolonne (F9-03).
"""

import io

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.worksheet import Worksheet

from app.domain.imports import ACTION_COLUMNS, RISK_COLUMNS, SHEET_ACTIONS, SHEET_RISKS, Column

_INSTRUCTIONS = {
    "da": (
        "Vejledning",
        [
            "Udfyld arket 'Risks' med én risiko pr. række og 'Mitigating Actions' med én "
            "handling pr. række.",
            "Arknavnene må ikke ændres. Overskrifterne i række 1 må ikke ændres.",
            "Importreference forbinder handlinger med risici (fx R1, R2) og skal være entydig.",
            "Titel og Risk Event er altid påkrævet. P og I er hele tal fra 1 til 5.",
            "Mangler Risk Objective, kategori, årsag, konsekvens, Inherent eller Residual, "
            "oprettes risikoen som kladde.",
            "Status: Open, Mitigating eller Accepted (tom = Open). "
            "Lukkede risici kan ikke importeres.",
            "Target kræver mindst én ikke-aflyst handling for risikoen og kobles til dem alle.",
            "Datoer angives som dato eller ÅÅÅÅ-MM-DD. Formler og makroer er ikke tilladt.",
            "Den, der importerer, bliver ansvarlig for alle risici og handlinger.",
            "Vurderinger får begrundelsen 'Importeret fra Excel'.",
        ],
    ),
    "en": (
        "Instructions",
        [
            "Fill in 'Risks' with one risk per row and 'Mitigating Actions' with one action "
            "per row.",
            "Do not rename the sheets or change the headers in row 1.",
            "The import reference links actions to risks (e.g. R1, R2) and must be unique.",
            "Title and Risk Event are always required. P and I are whole numbers from 1 to 5.",
            "If Risk Objective, category, cause, consequence, Inherent or Residual is missing, "
            "the risk is created as a draft.",
            "Status: Open, Mitigating or Accepted (blank = Open). Closed risks cannot be imported.",
            "Target requires at least one non-cancelled action for the risk and is linked "
            "to all of them.",
            "Enter dates as dates or YYYY-MM-DD. Formulas and macros are not allowed.",
            "The importing user becomes responsible for all risks and actions.",
            "Ratings get the rationale 'Imported from Excel'.",
        ],
    ),
}


def _header(sheet: Worksheet, columns: tuple[Column, ...], language: str) -> None:
    bold = Font(bold=True)
    for index, column in enumerate(columns, start=1):
        cell = sheet.cell(row=1, column=index, value=column.label(language))
        cell.font = bold
        letter = get_column_letter(index)
        sheet.column_dimensions[letter].width = max(14, len(column.label(language)) + 4)
    sheet.freeze_panes = "A2"


def _list_validation(sheet: Worksheet, column_index: int, values: list[str]) -> None:
    validation = DataValidation(
        type="list", formula1='"' + ",".join(values) + '"', allow_blank=True
    )
    letter = get_column_letter(column_index)
    validation.add(f"{letter}2:{letter}1001")
    sheet.add_data_validation(validation)


def build_template(language: str) -> bytes:
    language = "da" if language == "da" else "en"
    workbook = Workbook()
    title, lines = _INSTRUCTIONS[language]
    info = workbook.worksheets[0]
    info.title = title
    info.column_dimensions["A"].width = 110
    for row, line in enumerate(lines, start=1):
        info.cell(row=row, column=1, value=line)
    risks = workbook.create_sheet(SHEET_RISKS)
    _header(risks, RISK_COLUMNS, language)
    status_index = next(i for i, c in enumerate(RISK_COLUMNS, start=1) if c.key == "status")
    _list_validation(risks, status_index, ["Open", "Mitigating", "Accepted"])
    for key in ("inherentP", "inherentI", "residualP", "residualI", "targetP", "targetI"):
        index = next(i for i, c in enumerate(RISK_COLUMNS, start=1) if c.key == key)
        _list_validation(risks, index, ["1", "2", "3", "4", "5"])
    actions = workbook.create_sheet(SHEET_ACTIONS)
    _header(actions, ACTION_COLUMNS, language)
    status_index = next(i for i, c in enumerate(ACTION_COLUMNS, start=1) if c.key == "status")
    _list_validation(
        actions, status_index, ["Not Started", "In Progress", "Completed", "Cancelled"]
    )
    workbook.active = 1
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
