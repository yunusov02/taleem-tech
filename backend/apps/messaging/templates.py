"""Texts of the messages. A centre may write its own, with the same words in braces."""

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from apps.types import MessageKind


@dataclass(frozen=True)
class Template:
    text: str
    fields: frozenset[str]


def _template(text: str, *more: str) -> Template:
    return Template(text, frozenset([*re.findall(r"\{(\w+)\}", text), *more]))


DEFAULTS: dict[MessageKind, Template] = {
    MessageKind.DEBT: _template(
        "Assalomu alaykum! {student}ning o'qish uchun {amount} so'm qarzi bor. "
        "Iltimos, to'lovni amalga oshiring. {centre}"
    ),
    MessageKind.INSTALMENT: _template(
        "Eslatma: {student}ning o'qishi uchun {day} kuni {amount} so'm to'lash "
        "kelishilgan. {centre}"
    ),
    MessageKind.INSTALMENT_LATE: _template(
        "{student}ning o'qishi uchun {day} kuni to'lanadigan {amount} so'm hali "
        "kelmadi. Iltimos, to'lovni amalga oshiring. {centre}"
    ),
    MessageKind.FROZEN: _template(
        "{student}ning darslari {amount} so'm qarz sababli vaqtincha to'xtatildi. "
        "To'lov qilinsa, darslar o'sha kuni davom etadi. {centre}"
    ),
    MessageKind.ARRIVED: _template("{student} darsga keldi: {group}, soat {time}."),
    MessageKind.ABSENCE: _template(
        "{student} {day}, {time} dagi {group} darsiga kelmadi. {centre}"
    ),
    MessageKind.LESSON_MOVED: _template(
        "{group}: dars vaqti o'zgardi. Dars {day}, {time} da bo'ladi. {centre}",
        "student",
    ),
    MessageKind.LESSON_CANCELLED: _template(
        "{group}: {day}, {time} dagi dars bo'lmaydi. {centre}", "student"
    ),
    MessageKind.TRIAL: _template(
        "Sizni sinov darsiga kutamiz: {day}, {time}, {group}. {centre}", "name"
    ),
    MessageKind.UNMARKED: _template(
        "{group}: {day}, {time} dagi dars davomati belgilanmagan. Belgilab qo'ying.",
        "centre",
    ),
    MessageKind.NEW_LEAD: _template(
        "Yangi ariza: {name}, {phone}. Qayerdan: {source}.", "centre"
    ),
    MessageKind.MISSED_CALL: _template(
        "Qo'ng'iroqqa javob berilmadi: {name}, {phone}, soat {time}. Qayta "
        "qo'ng'iroq qiling.",
        "centre",
    ),
    MessageKind.NEW_CANDIDATE: _template(
        "Yangi nomzod: {name}, {phone}. Vakansiya: {vacancy}.", "centre"
    ),
    MessageKind.DOCUMENT_ENDS: _template(
        "{staff}: {document} muddati {day} kuni tugaydi.", "centre"
    ),
    MessageKind.LEAVE_ASKED: _template(
        "{staff} ta'til so'radi: {from} – {to}. {reason}", "centre"
    ),
    MessageKind.LEAVE_ANSWERED: _template(
        "Ta'til so'rovingiz {answer}: {from} – {to}. {comment}", "centre", "staff"
    ),
    # Not what was written: whoever sees the notification may be somebody else.
    MessageKind.CHAT: _template("{from} chatda yozdi.", "centre"),
    # Written by report.py: there is nothing to choose in it.
    MessageKind.DAILY_REPORT: _template("{report}"),
}

# Everything else goes to students, their parents and leads.
FOR_STAFF = {
    MessageKind.UNMARKED,
    MessageKind.NEW_LEAD,
    MessageKind.MISSED_CALL,
    MessageKind.NEW_CANDIDATE,
    MessageKind.DOCUMENT_ENDS,
    MessageKind.LEAVE_ASKED,
    MessageKind.LEAVE_ANSWERED,
    MessageKind.CHAT,
    MessageKind.DAILY_REPORT,
}

PLACE = re.compile(r"\{(\w*)\}")


def unknown_fields(kind: MessageKind, text: str) -> list[str]:
    """Words in braces that this kind of message cannot fill in."""
    return sorted(set(PLACE.findall(text)) - DEFAULTS[kind].fields)


def render(text: str, values: dict[str, str]) -> str:
    """Not `str.format`: the text was written by a user."""
    filled = PLACE.sub(lambda place: values.get(place[1], ""), text)
    return re.sub(r"[ \t]+", " ", filled).strip()


_MONTHS = (
    "yanvar", "fevral", "mart", "aprel", "may", "iyun",
    "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr",
)  # fmt: skip


def say_day(day: date) -> str:
    return f"{day.day}-{_MONTHS[day.month - 1]}"


def say_money(amount: Decimal) -> str:
    return f"{amount:,.0f}".replace(",", " ")
