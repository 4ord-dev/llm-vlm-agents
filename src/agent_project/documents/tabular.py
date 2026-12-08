"""Read a table from a CSV or XLSX file as rows of text."""

from __future__ import annotations

import csv
import io
import re
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import range_boundaries

CSV_ENCODING = "utf-8-sig"
CSV_SNIFF_BYTES = 4096
CSV_DELIMITERS = ",;\t|"
DEFAULT_DELIMITER = ","
CELL_RANGE = re.compile(r"^[A-Za-z]{1,3}\d+(:[A-Za-z]{1,3}\d+)?$")
MAX_TABLE_ROWS = 2000


class TableError(ValueError):
    """The file cannot be read as a table; the message is for the model."""


def is_cell_range(text: str) -> bool:
    """True for A1 or A1:C9 style references."""
    return bool(CELL_RANGE.match(text.strip()))


def _text(value: object) -> str:
    return "" if value is None else str(value)


def read_csv_rows(path: Path) -> list[list[str]]:
    """CSV rows; the delimiter is sniffed and a UTF-8 BOM is dropped."""
    text = path.read_text(encoding=CSV_ENCODING)
    try:
        dialect = csv.Sniffer().sniff(text[:CSV_SNIFF_BYTES], delimiters=CSV_DELIMITERS)
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = DEFAULT_DELIMITER
    return [list(row) for row in csv.reader(io.StringIO(text), delimiter=delimiter)]


def read_sheet_rows(
    path: Path,
    sheet: str | None = None,
    cell_range: str | None = None,
    *,
    computed: bool = True,
) -> list[list[str]]:
    """Rows of one sheet or range; `computed` prefers cached formula results."""
    workbook = load_workbook(path, data_only=computed, read_only=False)
    try:
        if sheet and sheet not in workbook.sheetnames:
            raise TableError(
                f"No sheet named {sheet}: {', '.join(workbook.sheetnames)}"
            )
        worksheet = workbook[sheet] if sheet else workbook.worksheets[0]
        if cell_range:
            left, top, right, bottom = range_boundaries(cell_range)
            rows = worksheet.iter_rows(
                min_row=top,
                max_row=bottom,
                min_col=left,
                max_col=right,
                values_only=True,
            )
        else:
            rows = worksheet.iter_rows(values_only=True)
        return [[_text(cell) for cell in row] for row in rows][:MAX_TABLE_ROWS]
    finally:
        workbook.close()


def read_table(
    path: Path, sheet: str | None = None, cell_range: str | None = None
) -> list[list[str]]:
    """Rows of a .csv or .xlsx file."""
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return read_csv_rows(path)[:MAX_TABLE_ROWS]
    if suffix in (".xlsx", ".xlsm"):
        return read_sheet_rows(path, sheet, cell_range)
    raise TableError(f"Not a table file: {path.name}")
