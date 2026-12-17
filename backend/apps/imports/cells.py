"""Turns what people write in Excel into values.

Generous with spelling (alphabet, apostrophes, spaces, "600 000 so'm"), strict where
a guess could be wrong: then the person sees which cell to correct.
"""

import re
import unicodedata
from collections.abc import Callable, Iterable
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from enum import Enum
from typing import Any, Generic, TypeVar

from openpyxl.utils.datetime import from_excel

from apps.errors import ErrorCode
from apps.types import Weekday
from apps.validator import phone_validator

T = TypeVar("T")


class CellError(ValueError):
    """`code` is an ErrorCode or, as in the forms, the name of a broken rule."""

    def __init__(self, code: str, **details: Any):
        super().__init__(getattr(code, "value", code))
        self.code = code
        self.details = details


# --- text -----------------------------------------------------------------

_LATIN = str.maketrans(
    {
        **dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя", [
            "a", "b", "v", "g", "d", "e", "yo", "j", "z", "i", "y", "k", "l", "m", "n",
            "o", "p", "r", "s", "t", "u", "f", "x", "ts", "ch", "sh", "sh", "", "i", "",
            "e", "yu", "ya",
        ], strict=True)),
        "ў": "o", "қ": "q", "ғ": "g", "ҳ": "h",
    }
)  # fmt: skip


def normalise(value: Any) -> str:
    """Equal for "O'quvchi", "oʻquvchi" and "ЎҚУВЧИ"."""
    text = unicodedata.normalize("NFKC", str(value)).casefold().translate(_LATIN)
    # Lm: the letter-like apostrophes of the Uzbek alphabet.
    return "".join(c for c in text if c.isalnum() and unicodedata.category(c) != "Lm")


def text(value: Any) -> str:
    if isinstance(value, float) and value.is_integer():
        value = int(value)  # a phone number or the name of a group
    if isinstance(value, datetime):
        value = f"{value:%d.%m.%Y}"
    return " ".join(str(value).split())


# --- numbers --------------------------------------------------------------

_CURRENCY = re.compile(r"(so\W?m|sum|сум|сўм|uzs)\.?$", re.IGNORECASE)
_THOUSANDS = re.compile(r"[+-]?\d{1,3}([.,]\d{3})+")
_NUMBER = re.compile(r"[+-]?\d+([.,]\d+)?")


def number(value: Any) -> Decimal:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return Decimal(str(value))
    written = "".join(_CURRENCY.sub("", str(value).strip()).split())
    written = written.replace("\N{MINUS SIGN}", "-").replace("'", "")
    if _THOUSANDS.fullmatch(written):
        return Decimal(re.sub("[.,]", "", written))
    if _NUMBER.fullmatch(written):
        return Decimal(written.replace(",", "."))
    raise CellError("decimal_parsing")


def whole_number(value: Any) -> int:
    result = number(value)
    if result != result.to_integral_value():
        raise CellError("int_parsing")
    return int(result)


# --- days and times -------------------------------------------------------

_DATES = ("%d.%m.%Y", "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%y")
# Days as Excel stores them, from 1954 to 2064: the cell has lost its date format.
_SERIAL_DAYS = range(20_000, 60_000)


def day(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)) and int(value) in _SERIAL_DAYS:
        return from_excel(int(value)).date()
    written = str(value).strip().rstrip(".")
    for pattern in _DATES:
        try:
            return datetime.strptime(written, pattern).date()
        except ValueError:
            continue
    raise CellError("date_parsing")


_TIME = re.compile(r"(\d{1,2})(?:[:.\-](\d{2}))?(?::\d{2})?")


def clock_time(value: Any) -> time:
    if isinstance(value, datetime):
        return value.time()
    if isinstance(value, time):
        return value
    if isinstance(value, timedelta):
        value = value / timedelta(days=1)
    if isinstance(value, float) and 0 < value < 1:
        minutes = round(value * 24 * 60)
        return time(minutes // 60, minutes % 60)
    if found := _TIME.fullmatch(text(value)):
        hour, minute = int(found[1]), int(found[2] or 0)
        if hour < 24 and minute < 60:
            return time(hour, minute)
    raise CellError("time_parsing")


_DAY_NAMES = {
    Weekday.MONDAY: ("du", "dush", "dushanba", "пн", "пон", "понедельник"),
    Weekday.TUESDAY: ("se", "sesh", "seshanba", "вт", "втор", "вторник"),
    Weekday.WEDNESDAY: ("cho", "chor", "chorshanba", "ср", "сред", "среда"),
    Weekday.THURSDAY: ("pa", "pay", "payshanba", "чт", "четверг"),
    Weekday.FRIDAY: ("ju", "jum", "juma", "пт", "пят", "пятница"),
    Weekday.SATURDAY: ("sha", "shan", "shanba", "сб", "суб", "суббота"),
    Weekday.SUNDAY: ("ya", "yak", "yakshanba", "вс", "вос", "воскресенье"),
}
_DAYS = {
    normalise(name): (weekday,)
    for weekday, names in _DAY_NAMES.items()
    for name in (*names, weekday.value)
}
# Every second day is what most groups in Uzbekistan have.
_ODD = (Weekday.MONDAY, Weekday.WEDNESDAY, Weekday.FRIDAY)
_EVEN = (Weekday.TUESDAY, Weekday.THURSDAY, Weekday.SATURDAY)
_DAYS |= {normalise(name): _ODD for name in ("toq", "нечет", "нечетные", "нечётные")}
_DAYS |= {normalise(name): _EVEN for name in ("juft", "чет", "четные", "чётные")}
_FILLERS = {normalise(word) for word in ("kun", "kunlar", "kunlari", "дни", "va", "и")}


def weekdays(value: Any) -> list[Weekday]:
    """ "Du, Cho, Ju", "toq kunlar", "Пн/Ср/Пт"."""
    written = str(value)
    words = [normalise(word) for word in re.split(r"[\s,;/+.\-–]+", written)]
    words = [word for word in words if word and word not in _FILLERS]
    if not words or any(word not in _DAYS for word in words):
        raise CellError("weekdays")
    if len(words) == 2 and re.search(r"[-–]", written):
        raise CellError("weekdays")  # "Du-Sha": two days, or from Monday to Saturday?
    chosen = {weekday for word in words for weekday in _DAYS[word]}
    return [weekday for weekday in Weekday if weekday in chosen]


# --- one of a list --------------------------------------------------------

_YES = {normalise(word) for word in ("ha", "да", "yes", "true", "1")}
_NO = {normalise(word) for word in ("yo'q", "нет", "no", "false", "0")}


def yes_or_no(value: Any) -> bool:
    word = normalise(value)
    if word not in _YES | _NO:
        raise CellError(ErrorCode.NOT_IN_LIST, value=text(value))
    return word in _YES


class Choices(Generic[T]):
    """Things that are chosen by what they are called: a branch, a way of paying."""

    def __init__(self) -> None:
        self.labels: list[str] = []  # for the list in the template
        self._exact: dict[str, dict[T, None]] = {}
        self._loose: dict[str, dict[T, None]] = {}

    def add(self, value: T, label: str, *other_names: str | None) -> None:
        self.labels.append(label)
        for name in filter(None, (label, *other_names)):
            self._exact.setdefault(text(name).casefold(), {})[value] = None
            self._loose.setdefault(normalise(name), {})[value] = None

    def __len__(self) -> int:
        return len(self.labels)

    def _matches(self, written: str) -> Iterable[T]:
        # "B1" and "B1+" are different courses, so the exact name comes first.
        if found := self._exact.get(written.casefold()):
            return found
        if found := self._loose.get(normalise(written)):
            return found
        try:
            return self._loose.get(normalise(phone_validator(written)), ())
        except ValueError:
            return ()

    def find(self, value: Any, prefer: Callable[[T], bool] | None = None) -> T:
        """`prefer` decides between several with the same name."""
        written = text(value)
        found = list(self._matches(written))
        if len(found) > 1 and prefer is not None:
            found = list(filter(prefer, found)) or found
        if not found:
            raise CellError(ErrorCode.NOT_IN_LIST, value=written)
        if len(found) > 1:
            raise CellError(ErrorCode.SEVERAL_MATCH, value=written)
        return found[0]


def choices_of(labels: dict[Enum, dict[str, str]], language: str) -> Choices[Enum]:
    """The values of an enum. All languages are understood, one is shown."""
    choices = Choices()
    for value, names in labels.items():
        choices.add(value, names[language], *names.values(), value.value)
    return choices
