"""Create, read and change .xlsx files with openpyxl."""

from __future__ import annotations

import re
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from openpyxl.utils import range_boundaries
from openpyxl.utils.cell import column_index_from_string, coordinate_from_string
from openpyxl.utils.exceptions import CellCoordinatesException

from agent_project.documents.constants import (
    BAD_SHEET_NAME,
    FORMULA_PREFIX,
    NO_SUCH_SHEET,
    NUMBER_PATTERN,
    SHEET_EXISTS,
    SHEET_TITLE_MAX,
)
from agent_project.documents.tabular import MAX_TABLE_ROWS
from agent_project.documents.tool_args import SheetSpec


class SheetError(ValueError):
    """The request cannot be applied; the message is for the model."""


def cell_value(text: str) -> str | int | float:
    """Numbers become numbers, "=..." stays a formula, anything else stays text."""
    stripped = text.strip()
    if stripped.startswith(FORMULA_PREFIX):
        return stripped
    if not re.match(NUMBER_PATTERN, stripped):
        return text
    return float(stripped) if "." in stripped else int(stripped)


def _write_rows(sheet, rows: list[list[str]], top: int, left: int) -> int:
    count = 0
    for row_offset, row in enumerate(rows):
        for column_offset, text in enumerate(row):
            sheet.cell(
                row=top + row_offset, column=left + column_offset
            ).value = cell_value(text)
            count += 1
    return count


def create_xlsx(path: Path, sheets: list[SheetSpec], header: bool) -> None:
    """Write a new workbook with the given sheets."""
    workbook = Workbook()
    workbook.remove(workbook.active)
    for spec in sheets:
        title = _valid_title(spec.name, workbook.sheetnames)
        sheet = workbook.create_sheet(title)
        _write_rows(sheet, spec.rows, 1, 1)
        if header and spec.rows:
            for cell in sheet[1]:
                cell.font = Font(bold=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(str(path))


def _valid_title(name: str, existing: list[str]) -> str:
    title = name.strip()
    if not title or len(title) > SHEET_TITLE_MAX or re.search(r"[\[\]:*?/\\]", title):
        raise SheetError(BAD_SHEET_NAME)
    if title in existing:
        raise SheetError(SHEET_EXISTS.format(sheet=title))
    return title


def read_cells(
    path: Path, sheet: str | None, cell_range: str | None
) -> tuple[list[str], str, list[list[str]]]:
    """Sheet names, the sheet read, and rows. A formula without a stored result
    shows as its formula text, so freshly written sheets read back."""
    formulas = load_workbook(path, data_only=False)
    values = load_workbook(path, data_only=True)
    try:
        names = list(formulas.sheetnames)
        chosen = sheet or names[0]
        if chosen not in names:
            raise SheetError(
                NO_SUCH_SHEET.format(sheet=chosen, sheets=", ".join(names))
            )
        bounds = _bounds(cell_range)
        shown = [
            [
                _show(computed, formula)
                for computed, formula in zip(vrow, frow, strict=True)
            ]
            for vrow, frow in zip(
                values[chosen].iter_rows(**bounds, values_only=True),
                formulas[chosen].iter_rows(**bounds, values_only=True),
                strict=True,
            )
        ]
        return names, chosen, shown[:MAX_TABLE_ROWS]
    finally:
        formulas.close()
        values.close()


def _bounds(cell_range: str | None) -> dict[str, int]:
    if not cell_range:
        return {}
    left, top, right, bottom = range_boundaries(cell_range)
    return {"min_row": top, "max_row": bottom, "min_col": left, "max_col": right}


def _show(computed: object, formula: object) -> str:
    shown = computed if computed is not None else formula
    return "" if shown is None else str(shown)


def write_cells(path: Path, sheet: str, start_cell: str, rows: list[list[str]]) -> int:
    """Write rows from `start_cell`; formulas stay formulas. Returns cells written."""
    workbook = load_workbook(path)
    try:
        if sheet not in workbook.sheetnames:
            raise SheetError(
                NO_SUCH_SHEET.format(sheet=sheet, sheets=", ".join(workbook.sheetnames))
            )
        try:
            letters, top = coordinate_from_string(start_cell)
        except CellCoordinatesException as error:
            raise SheetError(str(error)) from error
        count = _write_rows(
            workbook[sheet], rows, top, column_index_from_string(letters)
        )
        workbook.save(str(path))
        return count
    finally:
        workbook.close()


def add_sheet(path: Path, name: str) -> str:
    """Add an empty sheet and return its title."""
    workbook = load_workbook(path)
    try:
        title = _valid_title(name, workbook.sheetnames)
        workbook.create_sheet(title)
        workbook.save(str(path))
        return title
    finally:
        workbook.close()
