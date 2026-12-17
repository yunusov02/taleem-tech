"""The public page as ready HTML: it opens fast, and search engines and Telegram read it.

It has no scripts at all. What the centre has written goes through the escaping of
Jinja, and the headers forbid everything that the page does not need.
"""

import uuid
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Any, cast

import phonenumbers
from fastapi.responses import HTMLResponse
from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from apps.clock import today
from apps.course.models import Course
from apps.documents.paper import money
from apps.documents.words import Language
from apps.site.service import Content, link_of
from apps.types import SiteColour

HERE = Path(__file__).parent
PICTURES = "/api/v1/site-pictures"
# Dark enough for white letters on them: at least 4.5 to 1.
COLOURS = {
    SiteColour.BLUE: "#3264de",
    SiteColour.GREEN: "#1c7a4a",
    SiteColour.VIOLET: "#6d3fc4",
    SiteColour.ORANGE: "#b4540a",
    SiteColour.RED: "#b3263a",
    SiteColour.INK: "#1b2540",
}
HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; img-src 'self'; font-src 'self'; "
        "style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; "
        "frame-ancestors 'none'"
    ),
    "Cache-Control": "no-cache",
    "X-Content-Type-Options": "nosniff",
}

_WORDS = {
    "apply": ("Ariza qoldirish", "Оставить заявку"),
    "courses": ("Kurslar", "Курсы"),
    "about": ("Biz haqimizda", "О нас"),
    "numbers": ("Raqamlarda", "В цифрах"),
    "teachers": ("O'qituvchilar", "Преподаватели"),
    "results": ("Natijalar", "Результаты"),
    "reviews": ("Fikrlar", "Отзывы"),
    "gallery": ("Suratlar", "Фотографии"),
    "questions": ("Savollar", "Вопросы"),
    "branches": ("Manzillar", "Адреса"),
    "form": ("Ariza qoldiring", "Оставьте заявку"),
    "form_text": (
        "Raqamingizni qoldiring, qo'ng'iroq qilib hammasini tushuntiramiz.",
        "Оставьте номер, мы позвоним и всё расскажем.",
    ),
    "name": ("Ismingiz", "Ваше имя"),
    "phone": ("Telefon raqamingiz", "Ваш телефон"),
    "course": ("Qaysi kurs", "Какой курс"),
    "any_course": ("Hali bilmayman", "Пока не знаю"),
    "branch": ("Qaysi filial", "Какой филиал"),
    "send": ("Yuborish", "Отправить"),
    "sent": ("Arizangiz qabul qilindi", "Заявка принята"),
    "sent_text": ("Tez orada qo'ng'iroq qilamiz.", "Скоро мы вам позвоним."),
    "on_map": ("Xaritada ko'rish", "Показать на карте"),
    "months": ("{count} oy", "{count} мес."),
    "lessons": ("{count} ta dars", "уроков: {count}"),
    "monthly": ("{sum} so'm, oyiga", "{sum} сум в месяц"),
    "per_lesson": ("{sum} so'm, har dars uchun", "{sum} сум за урок"),
    "per_course": ("{sum} so'm, butun kurs uchun", "{sum} сум за весь курс"),
    "wrong_name": (
        "Ismingizni yozing: kamida ikki harf.",
        "Напишите имя: не меньше двух букв.",
    ),
    "wrong_phone": (
        "Raqamni tekshiring, masalan 90 123 45 67.",
        "Проверьте номер, например 90 123 45 67.",
    ),
    "wait": (
        "Ko'p urinish bo'ldi. Bir soatdan keyin yuboring yoki qo'ng'iroq qiling.",
        "Слишком много попыток. Отправьте через час или позвоните.",
    ),
    "closed": (
        "Hozir ariza qabul qilinmayapti. Qo'ng'iroq qiling.",
        "Сейчас заявки не принимаются. Позвоните нам.",
    ),
    "missing": ("Bunday sahifa yo'q", "Такой страницы нет"),
    "missing_text": (
        "Havolani tekshiring yoki markazning o'zidan so'rang.",
        "Проверьте ссылку или спросите у самого центра.",
    ),
}


def say(word: str, language: Language, **values: object) -> str:
    return _WORDS[word][language == "ru"].format(**values)


@dataclass
class Answer:
    """What the visitor has typed, and what came of it."""

    name: str = ""
    phone_number: str = ""
    course_id: str = ""
    branch_id: str = ""
    came_from: str = ""  # the code of a campaign
    wrong: dict[str, str] = field(
        default_factory=lambda: dict.fromkeys(("form", "name", "phone_number"), "")
    )
    is_sent: bool = False


def spaced(number: str) -> str:
    """+998901234567 → +998 90 123 45 67"""
    try:
        parsed = phonenumbers.parse(number)
    except phonenumbers.NumberParseException:
        return number
    shown = phonenumbers.PhoneNumberFormat.INTERNATIONAL
    return phonenumbers.format_number(parsed, shown)


def _about(course: Course, language: Language) -> str:
    """Level, months and lessons in one line."""
    months, lessons = course.duration_months, course.lessons_count
    parts = [
        course.level,
        months and say("months", language, count=months),
        lessons and say("lessons", language, count=lessons),
    ]
    return ", ".join(part for part in parts if part)


def _price(course: Course, language: Language) -> str:
    if not course.price:
        return ""
    return say(course.price_type.value, language, sum=money(course.price))


def _on_map(branch: Any) -> str | None:
    if branch.latitude is None:
        return None
    point = f"{branch.longitude:.5f},{branch.latitude:.5f}"
    return f"https://yandex.com/maps/?pt={point}&z=16"


def _picture(picture_id: object) -> str:
    return f"{PICTURES}/{uuid.UUID(str(picture_id))}"


_templates = Environment(
    loader=FileSystemLoader(HERE / "templates"),
    autoescape=select_autoescape(default=True),
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)
_templates.filters |= {"spaced": spaced, "picture": _picture, "on_map": _on_map}


def draw(content: Content, answer: Answer | None = None) -> str:
    site = content.site
    language = cast(Language, site.language)
    return _templates.get_template("page.html").render(
        content=content,
        site=site,
        centre=content.centre,
        blocks=content.shown(),
        answer=answer or Answer(),
        colour=COLOURS[SiteColour(site.colour)],
        language=language,
        public_url=content.centre.public_url,
        link=link_of(site, content.centre),
        year=today().year,
        say=lambda word, **values: say(word, language, **values),
        about=lambda course: _about(course, language),
        price=lambda course: _price(course, language),
    )


def show(html: str, status: int = 200) -> HTMLResponse:
    return HTMLResponse(html, status, headers=HEADERS)


def show_missing() -> HTMLResponse:
    """In both languages: nobody knows whose page it should have been."""
    html = _templates.get_template("missing.html").render(
        colour=COLOURS[SiteColour.BLUE],
        texts=[(say("missing", x), say("missing_text", x)) for x in ("uz", "ru")],
    )
    return show(html, 404)


FONTS = {"archivo.woff2", "golos.woff2"}
FOR_A_MONTH = int(timedelta(days=30).total_seconds())
