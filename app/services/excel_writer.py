from __future__ import annotations

from io import BytesIO
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font

from app.services.parser import HEADERS

DETAIL_SHEET_NAME = 'Развернутый'


def write_invoice_rows_to_excel(rows: list[dict[str, str]], output_path: str | Path | None = None) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = DETAIL_SHEET_NAME

    _write_headers(sheet)
    _append_rows(sheet, rows)
    _autosize_columns(sheet)
    return _workbook_to_bytes(workbook)


def append_invoice_rows_to_excel(rows: list[dict[str, str]], existing_content: bytes | None = None) -> bytes:
    if existing_content:
        workbook = load_workbook(BytesIO(existing_content))
        sheet = workbook[DETAIL_SHEET_NAME] if DETAIL_SHEET_NAME in workbook.sheetnames else workbook.active
    else:
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = DETAIL_SHEET_NAME
        _write_headers(sheet)

    if sheet.max_row == 0:
        _write_headers(sheet)

    _append_rows(sheet, rows)
    _autosize_columns(sheet)
    return _workbook_to_bytes(workbook)


def get_existing_rows(content: bytes | None) -> list[dict[str, str]]:
    if not content:
        return []

    workbook = load_workbook(BytesIO(content), read_only=True)
    sheet = workbook[DETAIL_SHEET_NAME] if DETAIL_SHEET_NAME in workbook.sheetnames else workbook.active
    rows: list[dict[str, str]] = []
    for values in sheet.iter_rows(min_row=2, max_col=len(HEADERS), values_only=True):
        if values is None:
            continue
        row = {header: str(values[index] or '').strip() for index, header in enumerate(HEADERS)}
        if any(row.values()):
            rows.append(row)
    workbook.close()
    return rows


def _workbook_to_bytes(workbook) -> bytes:
    buffer = BytesIO()
    workbook.save(buffer)
    workbook.close()
    return buffer.getvalue()


def _write_headers(sheet) -> None:
    for index, header in enumerate(HEADERS, start=1):
        cell = sheet.cell(row=1, column=index, value=header)
        cell.font = Font(bold=True)


def _append_rows(sheet, rows: list[dict[str, str]]) -> None:
    start_row = max(sheet.max_row + 1, 2)
    for row_index, row in enumerate(rows, start=start_row):
        for column_index, header in enumerate(HEADERS, start=1):
            sheet.cell(row=row_index, column=column_index, value=row.get(header, ''))


def _autosize_columns(sheet) -> None:
    for column_cells in sheet.iter_cols(min_col=1, max_col=len(HEADERS)):
        max_length = max(len(str(cell.value or '')) for cell in column_cells)
        sheet.column_dimensions[column_cells[0].column_letter].width = min(max(max_length + 2, 12), 40)
