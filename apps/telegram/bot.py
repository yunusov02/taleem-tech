"""What the bot answers.

It has one task: to find out the phone number of a person. Messages then reach them,
and the Mini App knows who has opened it. Everything else is done in the Mini App.

The answer goes back as the response to the webhook, so nothing is sent from here.
"""

from typing import Any

from pydantic import TypeAdapter, ValidationError
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.messaging.models import TelegramAccount
from apps.settings import settings
from apps.telegram.accounts import find_account, remember
from apps.types import PhoneNumber

Answer = dict[str, Any] | None

TEXTS = {
    "uz": {
        "ask": (
            "Assalomu alaykum! Bu Tizm boti: dars jadvali, davomat va to'lovlar.\n\n"
            "Pastdagi tugma orqali telefon raqamingizni yuboring. "
            "Markazga bergan raqamingiz bilan bir xil bo'lsin."
        ),
        "share": "Telefon raqamimni yuborish",
        "wrong": "Boshqa odamning raqami to'g'ri kelmaydi. Pastdagi tugmani bosing.",
        "unknown": "Bu raqamni o'qib bo'lmadi. Markaz administratoriga murojaat qiling.",
        "thanks": "Rahmat! Endi markazdan xabarlar shu yerga keladi.",
        "known": "Jadval, davomat va to'lovlarni ko'rish uchun Tizmni oching.",
        "open": "Tizmni ochish",
    },
    "ru": {
        "ask": (
            "Здравствуйте! Это бот Tizm: расписание, посещаемость и оплаты.\n\n"
            "Отправьте свой номер телефона кнопкой внизу. "
            "Это должен быть тот номер, который вы дали учебному центру."
        ),
        "share": "Отправить мой номер",
        "wrong": "Номер другого человека не подойдёт. Нажмите кнопку внизу.",
        "unknown": "Не удалось прочитать номер. Обратитесь к администратору центра.",
        "thanks": "Спасибо! Теперь сообщения от центра будут приходить сюда.",
        "known": "Откройте Tizm, чтобы увидеть расписание, посещаемость и оплаты.",
        "open": "Открыть Tizm",
    },
}

_phone = TypeAdapter(PhoneNumber)


def language_of(person: dict[str, Any]) -> str:
    return "ru" if str(person.get("language_code", "")).startswith("ru") else "uz"


def open_button(language: str) -> dict[str, Any]:
    """Opens the Mini App."""
    button = {
        "text": TEXTS[language]["open"],
        "web_app": {"url": f"{settings.PUBLIC_URL}/tg"},
    }
    return {"inline_keyboard": [[button]]}


def _ask_number(language: str) -> dict[str, Any]:
    button = {"text": TEXTS[language]["share"], "request_contact": True}
    return {
        "keyboard": [[button]],
        "resize_keyboard": True,
        "one_time_keyboard": True,
    }


async def answer(session: AsyncSession, update: dict[str, Any]) -> Answer:
    """One event from Telegram. The caller commits."""
    if change := update.get("my_chat_member"):
        await _follow_block(session, change)
        return None
    message = update.get("message") or {}
    person = message.get("from") or {}
    # In a group there are other people's messages: the bot has no business there.
    if message.get("chat", {}).get("type") != "private" or "id" not in person:
        return None

    language = language_of(person)
    texts = TEXTS[language]

    def say(text: str, markup: dict[str, Any]) -> dict[str, Any]:
        return {
            "method": "sendMessage",
            "chat_id": person["id"],
            "text": texts[text],
            "reply_markup": markup,
        }

    if contact := message.get("contact"):
        # Anybody's card can be sent; only the person's own number is proven.
        if contact.get("user_id") != person["id"]:
            return say("wrong", _ask_number(language))
        try:
            number = f"+{str(contact.get('phone_number', '')).lstrip('+')}"
            number = _phone.validate_python(number)
        except ValidationError:
            return say("unknown", {"remove_keyboard": True})
        names = (person.get("first_name"), person.get("last_name"))
        account = TelegramAccount(
            telegram_id=person["id"],
            phone_number=number,
            name=" ".join(filter(None, names))[:200],
            language=language,
        )
        await remember(session, account)
        return say("thanks", open_button(language))

    account = await find_account(session, person["id"])
    if account is None:
        return say("ask", _ask_number(language))
    account.blocked_at = None  # they write to us, so they can hear us
    return say("known", open_button(language))


async def _follow_block(session: AsyncSession, change: dict[str, Any]) -> None:
    person = change.get("from") or {}
    account = await find_account(session, person.get("id", 0))
    if account is not None and change.get("chat", {}).get("type") == "private":
        status = change.get("new_chat_member", {}).get("status")
        account.blocked_at = clock.now() if status == "kicked" else None
