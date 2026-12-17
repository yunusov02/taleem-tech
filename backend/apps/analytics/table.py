"""A list as an Excel file. Knows nothing about what is in it."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from typing import Any, Literal

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from apps import clock
from apps.documents.words import Language, say

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_HEADER = PatternFill("solid", fgColor="1F3A5F")
_WHITE, _BOLD = Font(bold=True, color="FFFFFF"), Font(bold=True)
_FORMATS = {
    "money": "#,##0",
    "number": "0",
    "percent": "0%",
    "day": "DD.MM.YYYY",
    "moment": "DD.MM.YYYY HH:MM",
}


@dataclass(frozen=True)
class Column:
    uz: str
    ru: str
    width: int = 16
    kind: Literal["text", "money", "number", "percent", "day", "moment"] = "text"
    is_summed: bool = False

    def title(self, language: Language) -> str:
        return self.ru if language == "ru" else self.uz


def _value(value: Any) -> Any:
    if isinstance(value, datetime):  # Excel knows no time zones
        return value.astimezone(clock.TIMEZONE).replace(tzinfo=None)
    if isinstance(value, str):
        return ILLEGAL_CHARACTERS_RE.sub("", value)
    return value


def write_table(
    title: str,
    columns: Sequence[Column],
    rows: Iterable[Sequence[Any]],
    language: Language,
) -> bytes:
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet(title[:31])
    sheet.freeze_panes = "A2"
    for index, column in enumerate(columns, 1):
        sheet.column_dimensions[get_column_letter(index)].width = column.width

    def cell(value: Any, column: Column, font: Font | None = None) -> WriteOnlyCell:
        made = WriteOnlyCell(sheet, value=_value(value))
        if isinstance(value, str):
            # A name may begin with "=", and then it would become a formula.
            made.data_type = "s"
        elif isinstance(value, int | float | Decimal | date):
            made.number_format = _FORMATS.get(column.kind, "General")
        if font is not None:
            made.font = font
        return made

    header = []
    for column in columns:
        made = cell(column.title(language), column, _WHITE)
        made.fill = _HEADER
        made.alignment = Alignment(vertical="center", wrap_text=True)
        header.append(made)
    sheet.append(header)

    totals = [Decimal(0)] * len(columns)
    count = 0
    for row in rows:
        count += 1
        sheet.append([cell(*pair) for pair in zip(row, columns, strict=True)])
        for index, column in enumerate(columns):
            if column.is_summed and row[index] is not None:
                totals[index] += row[index]
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(columns))}{count + 1}"
    if count and any(column.is_summed for column in columns):
        last = [
            total if column.is_summed else None
            for total, column in zip(totals, columns, strict=True)
        ]
        last[0] = say("total", language)
        sheet.append([cell(*pair, _BOLD) for pair in zip(last, columns, strict=True)])

    result = BytesIO()
    workbook.save(result)
    return result.getvalue()
