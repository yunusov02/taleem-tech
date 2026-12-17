"""Which phone number belongs to which Telegram account."""

from sqlmodel import delete, or_, select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps.messaging.models import TelegramAccount


async def find_account(
    session: AsyncSession, telegram_id: int
) -> TelegramAccount | None:
    statement = select(TelegramAccount).where(
        TelegramAccount.telegram_id == telegram_id
    )
    return (await session.exec(statement)).first()


async def remember(session: AsyncSession, account: TelegramAccount) -> None:
    """The latest owner of a number is the right one. The caller commits."""
    await session.exec(
        delete(TelegramAccount).where(
            or_(
                TelegramAccount.telegram_id == account.telegram_id,
                TelegramAccount.phone_number == account.phone_number,
            )
        )
    )
    session.add(account)
