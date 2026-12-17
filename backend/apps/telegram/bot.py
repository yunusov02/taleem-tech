"""What the bot answers.

It has one task: to find out the phone number of a person. Messages then reach them,
and the Mini App knows who has opened it. Everything else is done in the Mini App.

The answer goes back as the response to the webhook, so nothing is sent from here.
"""

from typing import Any

from pydantic import TypeAdapter, ValidationError
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.auth.codes import code_for_bot
from apps.db.redis import forget, keep, kept
from apps.db.session import AsyncSessionLocal, Scope, enter_centre
from apps.door.bot import scan
from apps.door.code import MARK as DOOR
from apps.marketing.campaigns import Invitation, find_by_code, receive
from apps.messaging.models import TelegramAccount
from apps.settings import settings
from apps.telegram.accounts import find_account, remember
from apps.types import PhoneNumber

Answer = dict[str, Any] | None
A_DAY = 24 * 60 * 60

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
        "ask_lead": (
            "Assalomu alaykum! «{centre}» markaziga yozilish uchun pastdagi tugma "
            "orqali telefon raqamingizni yuboring, sizga qo'ng'iroq qilishadi."
        ),
        "lead": (
            "Rahmat! Raqamingiz «{centre}» markaziga yuborildi, "
            "tez orada sizga qo'ng'iroq qilishadi."
        ),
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
        "ask_lead": (
            "Здравствуйте! Чтобы записаться в центр «{centre}», отправьте свой номер "
            "телефона кнопкой внизу, и вам позвонят."
        ),
        "lead": (
            "Спасибо! Ваш номер отправлен в центр «{centre}», " "вам скоро позвонят."
        ),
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

    def say(text: str, markup: dict[str, Any], centre: str = "") -> dict[str, Any]:
        return {
            "method": "sendMessage",
            "chat_id": person["id"],
            "text": TEXTS[language][text].replace("{centre}", centre),
            "reply_markup": markup,
        }

    def tell_code(text: str) -> dict[str, Any]:
        return {
            "method": "sendMessage",
            "chat_id": person["id"],
            "text": text,
            "parse_mode": "HTML",
            "reply_markup": open_button(language),
        }

    # The link of a campaign or of a friend: https://t.me/bot?start=<code>
    command, _, code = str(message.get("text", "")).partition(" ")
    found = None
    if command == "/start" and code.startswith(DOOR):
        # The screen at the entrance. A stranger first sends the number, and scans again.
        if account := await find_account(session, person["id"]):
            account.blocked_at = None
            text = await scan(session, code.strip(), account.phone_number, language)
            return {
                "method": "sendMessage",
                "chat_id": person["id"],
                "text": text,
                "reply_markup": open_button(language),
            }
    elif command == "/start" and code:
        found = await find_by_code(session, code.strip()[:30])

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
        await session.commit()
        if code := await kept(_start(person)):
            found = await find_by_code(session, code)
        if found:
            await _add_lead(found, account)
            # Only now: if something fails, Telegram sends the number once more.
            await forget(_start(person))
            return say("lead", open_button(language), found.centre.name)
        if text := await code_for_bot(account):
            return tell_code(text)
        return say("thanks", open_button(language))

    account = await find_account(session, person["id"])
    if account is None:
        if found:
            await keep(_start(person), found.code, A_DAY)
            return say("ask_lead", _ask_number(language), found.centre.name)
        return say("ask", _ask_number(language))
    account.blocked_at = None  # they write to us, so they can hear us
    if found:
        await _add_lead(found, account)
        return say("lead", open_button(language), found.centre.name)
    if text := await code_for_bot(account):
        return tell_code(text)
    return say("known", open_button(language))


def _start(person: dict[str, Any]) -> str:
    """Whose link it was, until the person has sent the number."""
    return f"telegram-start:{person['id']}"


async def _add_lead(found: Invitation, account: TelegramAccount) -> None:
    async with AsyncSessionLocal() as session:
        await enter_centre(session, Scope(found.centre.id))
        await receive(
            session,
            name=account.name or None,
            phone_number=account.phone_number,
            campaign=found.campaign,
            friend=found.friend,
        )


async def _follow_block(session: AsyncSession, change: dict[str, Any]) -> None:
    person = change.get("from") or {}
    account = await find_account(session, person.get("id", 0))
    if account is not None and change.get("chat", {}).get("type") == "private":
        status = change.get("new_chat_member", {}).get("status")
        account.blocked_at = clock.now() if status == "kicked" else None
