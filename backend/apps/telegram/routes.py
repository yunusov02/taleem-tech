import hashlib
import hmac
from typing import Annotated, Any

from fastapi import APIRouter, Body, Header, Response
from pydantic import Field
from sqlmodel import select

from apps import clock
from apps.auth.security import create_token
from apps.auth.service import issue_token
from apps.db.session import SessionDependency
from apps.errors import ApiError, ErrorCode
from apps.family.access import TOKEN_KIND, Family
from apps.schemas import Input, Output
from apps.settings import jwt_settings, settings
from apps.telegram.accounts import find_account
from apps.telegram.bot import answer
from apps.telegram.launch import LIFETIME, read_launch
from apps.users.models import User

# Works without a token of ours: Telegram says who it is, and signs it.
router = APIRouter()


def webhook_secret() -> str:
    """Telegram repeats it in every request, so nobody else can pretend to be it."""
    key = jwt_settings.SECRET_KEY.encode()
    text = f"telegram:{settings.TELEGRAM_BOT_TOKEN}"
    return hmac.new(key, text.encode(), hashlib.sha256).hexdigest()


@router.post("/webhook", include_in_schema=False, response_model=None)
async def webhook(
    update: Annotated[dict[str, Any], Body()],
    session: SessionDependency,
    secret: Annotated[
        str, Header(alias="X-Telegram-Bot-Api-Secret-Token", max_length=256)
    ] = "",
) -> dict[str, Any] | Response:
    if not settings.TELEGRAM_BOT_TOKEN or not hmac.compare_digest(
        secret.encode(), webhook_secret().encode()
    ):
        raise ApiError(ErrorCode.FORBIDDEN)
    reply = await answer(session, update)
    await session.commit()
    return reply or Response(status_code=200)


class LaunchInput(Input):
    init_data: str = Field(min_length=1, max_length=5000)


class LaunchTokens(Output):
    """A person may work in a centre, have children in one, both or neither."""

    phone_number: str | None = None  # empty: the bot does not know it yet
    staff: str | None = None
    family: str | None = None


@router.post("/session")
async def open_session(launch: LaunchInput, session: SessionDependency) -> LaunchTokens:
    """Log in from the Mini App. The tokens go into the Authorization header.

    Not a cookie: in the web version of Telegram our page is inside of another site.
    """
    telegram_id = read_launch(launch.init_data)
    if telegram_id is None:
        raise ApiError(ErrorCode.TELEGRAM_LAUNCH)
    account = await find_account(session, telegram_id)
    if account is None:
        return LaunchTokens()

    tokens = LaunchTokens(phone_number=account.phone_number)
    if await Family(session, account.phone_number).students():
        data = {"telegram": telegram_id}
        tokens.family = create_token(TOKEN_KIND, data, LIFETIME)
    statement = select(User).where(
        User.phone_number == account.phone_number, User.is_active
    )
    user = (await session.exec(statement)).first()
    if user is not None:
        try:
            tokens.staff = await issue_token(user, expires_in=LIFETIME)
        except ApiError as error:
            if error.code is not ErrorCode.NO_ACTIVE_CENTRE:
                raise
        else:
            user.last_login_at = clock.now()
            await session.commit()
    return tokens
