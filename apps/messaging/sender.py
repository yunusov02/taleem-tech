"""Takes messages from the queue and sends them, in all centres together."""

import logging
from datetime import timedelta

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.centre.models import Centre
from apps.db.session import AsyncSessionLocal
from apps.messaging import channels
from apps.messaging.channels import Blocked, SendError, TryLater
from apps.messaging.models import Message, MessageRule, PushDevice, TelegramAccount
from apps.messaging.templates import FOR_STAFF
from apps.messaging.webpush import has_push, push
from apps.telegram.bot import open_button
from apps.types import MessageChannel, MessageKind, MessageStatus
from apps.users.models import User

logger = logging.getLogger(__name__)

AT_ONCE = 500  # the next run goes on with the rest
MAX_ATTEMPTS = 5
LONGEST_PUSH = 1000  # characters, the phone shows fewer
# For messages that are not about one lesson or one lead.
PAGES = {
    MessageKind.MISSED_CALL: "/calls?show=missed",
    MessageKind.NEW_CANDIDATE: "/hiring",
    MessageKind.DOCUMENT_ENDS: "/staff?tab=documents",
    MessageKind.LEAVE_ASKED: "/staff?tab=leaves",
    MessageKind.LEAVE_ANSWERED: "/my-work",
    MessageKind.DAILY_REPORT: "/overview",
}


async def send_due() -> int:
    """Each message by itself: what has been sent stays sent, whatever happens next."""
    for number in range(AT_ONCE):
        async with AsyncSessionLocal() as session:
            statement = (
                select(Message)
                .where(
                    Message.status == MessageStatus.PENDING,
                    Message.send_after <= clock.now(),
                )
                .order_by(Message.send_after, Message.created_at)
                .limit(1)
                # Another worker may be busy with it right now.
                .with_for_update(skip_locked=True)
            )
            message = (await session.exec(statement)).first()
            if message is None:
                return number
            await _send(session, message)
            await session.commit()
    return AT_ONCE


async def _send(session: AsyncSession, message: Message) -> None:
    now = clock.now()
    if message.expires_at <= now:
        message.status = MessageStatus.EXPIRED
        return
    message.attempts += 1
    try:
        message.channel = await _deliver(session, message)
    except TryLater as error:
        message.error = str(error)[:300]
        if message.attempts >= MAX_ATTEMPTS:
            message.status = MessageStatus.FAILED
            logger.error("A message was not sent: %s", error)
        wait = error.seconds or 60 * 2**message.attempts
        message.send_after = now + timedelta(seconds=wait)
    except SendError as error:
        message.error = str(error)[:300]
        message.status = MessageStatus.FAILED
        logger.error("A message was refused: %s", error)
    else:
        message.error = None
        if message.channel is None:
            message.status = MessageStatus.UNREACHABLE
        else:
            message.status, message.sent_at = MessageStatus.SENT, now


async def _deliver(session: AsyncSession, message: Message) -> MessageChannel | None:
    """SMS costs money, so it comes last. None: there is no way to this person."""
    # Whoever has turned notifications on wants them there. The report is long: a
    # notification shows its first lines, so it stays in Telegram if it can.
    ways = [_by_push, _by_telegram]
    if message.kind is MessageKind.DAILY_REPORT:
        ways.reverse()
    for way in ways:
        if channel := await way(session, message):
            return channel
    if channels.has_sms():
        statement = select(MessageRule.use_sms).where(
            MessageRule.centre_id == message.centre_id,
            MessageRule.kind == message.kind,
        )
        if (await session.exec(statement)).first():
            await channels.sms(message.phone_number, message.text)
            return MessageChannel.SMS
    return None


def _page(message: Message) -> str:
    """What opens when the notification is pressed."""
    if message.lead_id:
        return f"/leads/{message.lead_id}"
    if message.lesson_id:
        return f"/lessons/{message.lesson_id}"
    if message.kind is MessageKind.CHAT:
        return f"/chat?with={message.key.split(':')[1]}"
    return PAGES[message.kind]


async def _by_push(session: AsyncSession, message: Message) -> MessageChannel | None:
    """To every browser where this person has allowed it."""
    if not has_push() or message.kind not in FOR_STAFF:
        return None
    devices = (
        select(PushDevice)
        .join(User, User.id == PushDevice.user_id)
        .where(User.phone_number == message.phone_number)
    )
    centre = await session.get_one(Centre, message.centre_id)
    trouble: TryLater | None = None
    is_sent = False
    for device in (await session.exec(devices)).all():
        try:
            await push(
                device.endpoint,
                device.p256dh,
                device.auth,
                seconds=int((message.expires_at - clock.now()).total_seconds()),
                title=centre.name,
                text=message.text[:LONGEST_PUSH],
                url=_page(message),
                tag=message.key,
            )
            is_sent = True
        except Blocked:
            await session.delete(device)
        except TryLater as error:
            trouble = error
        except SendError as error:
            logger.error("A notification was refused: %s", error)
    if is_sent:
        return MessageChannel.PUSH
    if trouble:
        raise trouble
    return None


async def _by_telegram(
    session: AsyncSession, message: Message
) -> MessageChannel | None:
    if channels.has_telegram():
        statement = select(TelegramAccount).where(
            TelegramAccount.phone_number == message.phone_number,
            TelegramAccount.blocked_at.is_(None),
        )
        account = (await session.exec(statement)).first()
        if account is not None:
            try:
                await channels.telegram(
                    "sendMessage",
                    chat_id=account.telegram_id,
                    text=message.text,
                    reply_markup=open_button(account.language),
                )
                return MessageChannel.TELEGRAM
            except Blocked:
                account.blocked_at = clock.now()
    return None
