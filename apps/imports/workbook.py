"""Reads and writes the Excel files themselves. Knows nothing about the centre."""

import zipfile
from dataclasses import dataclass, field
from io import BytesIO
from typing import Any, Literal

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.worksheet import Worksheet

from apps.errors import ApiError, ErrorCode
from apps.imports.cells import normalise

Language = Literal["uz", "ru"]

MAX_ROWS = 1000
MAX_BYTES = 5 * 1024 * 1024
# A small archive can contain gigabytes.
MAX_UNPACKED = 50 * 1024 * 1024
# Empty rows do not count, but somebody may have left a million of them.
_LAST_ROW = 20_000
_LAST_COLUMN = 100


@dataclass(frozen=True)
class Column:
    """`key` is the name of the field that the cell fills in."""

    key: str
    uz: str
    ru: str
    is_required: bool = False
    example: str = ""
    hint: dict[str, str] = field(default_factory=dict)
    number_format: str = "@"  # text: Excel must not turn a phone number into a number
    options: tuple[str, ...] = ()
    # The options are a help, other values are possible too ("Group A; Group B").
    is_open: bool = False

    def name(self, language: Language) -> str:
        return getattr(self, language)

    def title(self, language: Language) -> str:
        """With a star if the cell must be filled in."""
        return self.name(language) + (" *" if self.is_required else "")


@dataclass
class Sheet:
    titles: dict[str, str]  # key -> how the column is called in this file
    rows: list[tuple[int, dict[str, Any]]]  # number of the row in Excel, its cells
    ignored: list[str]  # columns that mean nothing to us


# --- reading --------------------------------------------------------------


def open_workbook(content: bytes) -> Workbook:
    try:
        with zipfile.ZipFile(BytesIO(content)) as archive:
            size = sum(entry.file_size for entry in archive.infolist())
        if size > MAX_UNPACKED:
            raise ApiError(ErrorCode.FILE_TOO_LARGE)
        return load_workbook(BytesIO(content), read_only=True, data_only=True)
    except ApiError:
        raise
    except Exception as error:  # a broken file fails in many ways
        raise ApiError(ErrorCode.FILE_UNREADABLE) from error


def _is_empty(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _match_titles(header: tuple[Any, ...], columns: list[Column]) -> dict[int, str]:
    names = {}
    for column in columns:
        for name in (column.uz, column.ru, column.key):
            names.setdefault(normalise(name), column.key)
    found: dict[int, str] = {}
    for index, title in enumerate(header):
        key = None if _is_empty(title) else names.get(normalise(title))
        if key is not None and key not in found.values():
            found[index] = key
    return found


def read_sheet(content: bytes, columns: list[Column], language: Language) -> Sheet:
    """The first sheet. Its first row with text holds the titles, in any order."""
    if len(content) > MAX_BYTES:
        raise ApiError(ErrorCode.FILE_TOO_LARGE)
    workbook = open_workbook(content)
    try:
        return _read(workbook.worksheets[0], columns, language)
    except (IndexError, zipfile.BadZipFile, ValueError, KeyError) as error:
        raise ApiError(ErrorCode.FILE_UNREADABLE) from error
    finally:
        workbook.close()


def _read(worksheet: Worksheet, columns: list[Column], language: Language) -> Sheet:
    header, places, rows = None, {}, []
    cells = worksheet.iter_rows(
        max_row=_LAST_ROW, max_col=_LAST_COLUMN, values_only=True
    )
    for number, values in enumerate(cells, start=1):
        if all(map(_is_empty, values)):
            continue
        if header is None:
            header = values
            places = _match_titles(header, columns)
            missing = [
                column.name(language)
                for column in columns
                if column.is_required and column.key not in places.values()
            ]
            if missing:
                raise ApiError(ErrorCode.COLUMNS_MISSING, columns=", ".join(missing))
            continue
        row = {
            key: values[index]
            for index, key in places.items()
            if index < len(values) and not _is_empty(values[index])
        }
        if row:
            rows.append((number, row))
        if len(rows) > MAX_ROWS:
            raise ApiError(ErrorCode.TOO_MANY_ROWS, limit=MAX_ROWS)
    if not rows:
        raise ApiError(ErrorCode.FILE_EMPTY)
    return Sheet(
        titles={
            key: str(header[index]).strip().removesuffix("*").strip()
            for index, key in places.items()
        },
        rows=rows,
        ignored=[
            str(title).strip()
            for index, title in enumerate(header)
            if not _is_empty(title) and index not in places
        ],
    )


# --- the template ---------------------------------------------------------

_HEADER = PatternFill("solid", fgColor="1F3A5F")
_WHITE = Font(bold=True, color="FFFFFF")
_WRAP = Alignment(wrap_text=True, vertical="top")
_GUIDE = {
    "uz": ("Yo'riqnoma", "Ustun", "Shartmi", "Nima yoziladi", "Misol", "Ha", "Yo'q"),
    "ru": ("Инструкция", "Столбец", "Обязательно", "Что писать", "Пример", "Да", "Нет"),
}


def _write(sheet: Worksheet, row: int, column: int, value: str) -> Any:
    cell = sheet.cell(row, column, value)
    # The name of a group may begin with "=", and then it would become a formula.
    cell.data_type = "s"
    return cell


def _write_header(sheet: Worksheet, titles: list[str]) -> None:
    for index, title in enumerate(titles, start=1):
        cell = _write(sheet, 1, index, title)
        cell.font, cell.fill = _WHITE, _HEADER
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    sheet.row_dimensions[1].height = 32
    sheet.freeze_panes = "A2"


def _add_options(
    sheet: Worksheet, lists: Worksheet, index: int, options: tuple[str, ...]
) -> DataValidation:
    letter = get_column_letter(index)
    for row, option in enumerate(options, start=1):
        _write(lists, row, index, option)
    return DataValidation(
        type="list",
        formula1=f"'{lists.title}'!${letter}$1:${letter}${len(options)}",
        allow_blank=True,
    )


def write_template(title: str, columns: list[Column], language: Language) -> bytes:
    """An empty table, its explanation, and a hidden sheet with what can be chosen."""
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = title
    words = _GUIDE[language]
    guide = workbook.create_sheet(words[0])
    lists = workbook.create_sheet("lists")
    lists.sheet_state = "hidden"

    _write_header(sheet, [column.title(language) for column in columns])
    _write_header(guide, list(words[1:5]))
    for width, letter in zip((26, 14, 70, 26), "ABCD", strict=True):
        guide.column_dimensions[letter].width = width

    for index, column in enumerate(columns, start=1):
        letter = get_column_letter(index)
        dimension = sheet.column_dimensions[letter]
        dimension.width = max(16, len(column.title(language)) + 4)
        dimension.number_format = column.number_format
        hint = column.hint.get(language, "")
        if column.options:
            rule = _add_options(sheet, lists, index, column.options)
            rule.showErrorMessage = not column.is_open
            sheet.add_data_validation(rule)
            rule.add(f"{letter}2:{letter}{MAX_ROWS + 1}")

        line = (
            column.name(language),
            words[5] if column.is_required else words[6],
            hint,
            column.example,
        )
        for place, value in enumerate(line, start=1):
            _write(guide, index + 1, place, value).alignment = _WRAP

    result = BytesIO()
    workbook.save(result)
    return result.getvalue()
