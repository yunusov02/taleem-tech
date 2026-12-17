"""One-time codes for logging in. The bot sends them to the owner of the number."""

import hashlib
import hmac
import secrets

from sqlmodel import select

from apps import clock
from apps.crud import save
from apps.db.redis import (
    RedisError,
    attempts,
    count_attempt,
    forget,
    forget_attempts,
    keep,
    kept,
)
from apps.db.session import AsyncSessionLocal
from apps.errors import ApiError, ErrorCode
from apps.messaging import channels
from apps.messaging.models import TelegramAccount
from apps.settings import jwt_settings
from apps.users.models import User

LIFETIME = 5 * 60
GUESSES = 5  # for one code
QUARTER, A_DAY = 15 * 60, 24 * 60 * 60

TEXTS = {
    "uz": (
        "Tizmga kirish kodi: <code>{code}</code>\n\n"
        "5 daqiqa ishlaydi. Uni hech kimga aytmang, markaz xodimi ham so'ramaydi. "
        "Kodni siz so'ramagan bo'lsangiz, e'tibor bermang."
    ),
    "ru": (
        "Код для входа в Tizm: <code>{code}</code>\n\n"
        "Действует 5 минут. Никому его не сообщайте, сотрудники центра его не "
        "спрашивают. Если вы не запрашивали код, ничего не делайте."
    ),
}


def _code(phone: str) -> str:
    return f"login-code:{phone}"


def _wanted(phone: str) -> str:
    return f"login-wanted:{phone}"


def _sealed(phone: str, code: str) -> str:
    """Whoever looks into Redis does not see the codes."""
    key = jwt_settings.SECRET_KEY.encode()
    return hmac.new(key, f"code:{phone}:{code}".encode(), hashlib.sha256).hexdigest()


async def check_limits(address: str, phone: str) -> None:
    """Nobody's Telegram is flooded with codes, and guessing is hopeless."""
    limits = {
        f"code:{address}:{phone}": (5, QUARTER),
        f"code:{address}": (100, QUARTER),
        f"code:{phone}": (20, A_DAY),
    }
    try:
        for name, (limit, _) in limits.items():
            if await attempts(name) >= limit:
                raise ApiError(ErrorCode.TOO_MANY_ATTEMPTS)
        for name, (_, seconds) in limits.items():
            await count_attempt(name, seconds)
    except RedisError as error:
        raise ApiError(ErrorCode.SESSION_STORE_DOWN) from error


async def _new_code(phone: str) -> str:
    """The one before stops working."""
    code = f"{secrets.randbelow(10**6):06}"
    await forget_attempts(f"guesses:{phone}")
    await keep(_code(phone), _sealed(phone, code), LIFETIME)
    return code


async def send_code(phone: str) -> None:
    """Runs after the answer: how long it takes must not tell who works here."""
    async with AsyncSessionLocal() as session:
        user = select(User.id).where(User.phone_number == phone, User.is_active)
        if (await session.exec(user)).first() is None:
            return
        statement = select(TelegramAccount).where(TelegramAccount.phone_number == phone)
        account = (await session.exec(statement)).first()
        if account is None or account.blocked_at is not None:
            await keep(_wanted(phone), "1", 2 * LIFETIME)
            return
        text = TEXTS[account.language].replace("{code}", await _new_code(phone))
        try:
            await channels.telegram(
                "sendMessage",
                chat_id=account.telegram_id,
                text=text,
                parse_mode="HTML",
            )
        except channels.Blocked:
            account.blocked_at = clock.now()
            await save(session, account)
            await keep(_wanted(phone), "1", 2 * LIFETIME)
        except channels.SendError:
            pass  # they press the button again


async def code_for_bot(account: TelegramAccount) -> str | None:
    """Somebody asked for a code before the bot knew them: here it is."""
    phone = account.phone_number
    if not await kept(_wanted(phone)):
        return None
    await forget(_wanted(phone))
    return TEXTS[account.language].replace("{code}", await _new_code(phone))


async def use_code(phone: str, code: str) -> bool:
    """Works once. After a few wrong guesses a new one is needed."""
    expected = await kept(_code(phone))
    if expected is None:
        return False
    if await count_attempt(f"guesses:{phone}", LIFETIME) > GUESSES:
        await forget(_code(phone))
        return False
    if not hmac.compare_digest(expected, _sealed(phone, code)):
        return False
    return await forget(_code(phone))  # of two requests only one gets it
