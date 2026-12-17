"""Sends the news. Runs every minute; whoever does not answer is asked again later."""

import asyncio
import hashlib
import hmac
import json
import logging
import time
import uuid
from datetime import timedelta

import httpx
from sqlalchemy import delete, update
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock, outside
from apps.auth.permissions import Permission
from apps.centre.models import Centre
from apps.db.session import AsyncSessionLocal, Scope, enter_centre
from apps.enrollment.models import Enrollment
from apps.lessons.models import Lesson
from apps.marketing.models import Lead
from apps.open.models import Webhook, WebhookDelivery
from apps.open.reading import read_one
from apps.payments.models import Payment
from apps.student.models import Student
from apps.types import DeliveryState, WebhookEvent

logger = logging.getLogger(__name__)

TIMEOUT = 10  # seconds
# When to try again. A little more than two days in all.
AGAIN = [timedelta(minutes=m) for m in (1, 5, 30, 120, 360, 720, 1440, 1440)]
TOO_LONG = timedelta(days=3)  # nothing was accepted: switched off
KEPT = timedelta(days=30)
AT_ONCE = 10  # addresses
IN_A_ROW = 3  # failures: then it rests until the next run
RUNS_FOR = 40  # seconds, the next run is a minute later

SHOWS = {
    "student": Student,
    "enrollment": Enrollment,
    "payment": Payment,
    "lead": Lead,
    "lesson": Lesson,
}
# Which permission the person who chooses an event must have themselves.
NEEDS = {
    "student": Permission.STUDENTS_READ,
    "enrollment": Permission.STUDENTS_READ,
    "payment": Permission.PAYMENTS_READ,
    "lead": Permission.LEADS_READ,
    "lesson": Permission.GROUPS_READ,
}


def permission_for(event: str) -> Permission:
    return NEEDS[event.split(".")[0]]


def sign(secret: str, body: str, at: int) -> str:
    """The time is signed too, so an old message cannot be sent once more."""
    mark = hmac.new(secret.encode(), f"{at}.{body}".encode(), hashlib.sha256)
    return f"t={at},v1={mark.hexdigest()}"


async def _write_body(
    session: AsyncSession, hook: Webhook, delivery: WebhookDelivery
) -> str | None:
    """None: what it was about is gone."""
    data = None
    if delivery.event is not WebhookEvent.PING:
        model = SHOWS[delivery.event.value.split(".")[0]]
        # Sums and names only where they were asked for.
        allowed = frozenset(permission_for(event).value for event in hook.events)
        found = await read_one(session, model, delivery.entity_id, allowed)
        if found is None:
            return None
        data = found.model_dump(mode="json")
    told = {
        "id": str(delivery.id),
        "event": delivery.event.value,
        "created_at": delivery.created_at.isoformat(),
        "centre_id": str(hook.centre_id),
        "data": data,
    }
    return json.dumps(told, ensure_ascii=False)


async def _send(hook: Webhook, delivery: WebhookDelivery, body: str) -> str:
    """The answer, in a word: "200", "timeout"."""
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "Tizm-Webhooks/1",
        "Tizm-Event": delivery.event.value,
        "Tizm-Delivery": str(delivery.id),
        "Tizm-Signature": sign(hook.secret, body, int(clock.now().timestamp())),
    }
    try:
        async with (
            asyncio.timeout(TIMEOUT * 1.5),  # of everything, the name as well
            outside.ask(
                "POST",
                hook.url,
                timeout=TIMEOUT,
                headers=headers,
                content=body.encode(),
            ) as answer,
        ):
            return str(answer.status_code)
    except (TimeoutError, httpx.TimeoutException):
        return "timeout"
    except (outside.NotPublic, ValueError):
        return "not_public"
    except (httpx.HTTPError, OSError):
        return "unreachable"


def is_accepted(answer: str) -> bool:
    return answer.startswith("2")


async def _claim(
    hook_id: uuid.UUID, delivery_id: uuid.UUID | None = None
) -> tuple[Webhook, WebhookDelivery] | None:
    """The next one that is due. If we die on the way, it comes again."""
    async with AsyncSessionLocal() as session:
        statement = (
            select(Webhook, WebhookDelivery)
            .join(WebhookDelivery, WebhookDelivery.webhook_id == Webhook.id)
            .where(Webhook.id == hook_id, WebhookDelivery.state == "waiting")
            .with_for_update(of=WebhookDelivery, skip_locked=True)
            .limit(1)
        )
        if delivery_id is None:
            statement = statement.where(
                Webhook.is_active, WebhookDelivery.next_try_at <= clock.now()
            ).order_by(WebhookDelivery.created_at)
        else:
            statement = statement.where(WebhookDelivery.id == delivery_id)
        found = (await session.exec(statement)).first()
        if found is None:
            return None
        hook, delivery = found
        if delivery.body is None:
            await enter_centre(session, Scope(hook.centre_id))
            delivery.body = await _write_body(session, hook, delivery)
            if delivery.body is None:
                await session.delete(delivery)
                await session.commit()
                return await _claim(hook_id, delivery_id)
        delivery.next_try_at = clock.now() + AGAIN[min(delivery.tries, len(AGAIN) - 1)]
        delivery.tries += 1
        delivery.tried_at = clock.now()
        await session.commit()
        return hook, delivery


async def _remember(hook: Webhook, delivery: WebhookDelivery, answer: str) -> None:
    now = clock.now()
    values = {"answer": answer}
    if is_accepted(answer):
        values["state"] = DeliveryState.DELIVERED
    elif delivery.tries >= len(AGAIN):
        values["state"] = DeliveryState.FAILED
    async with AsyncSessionLocal() as session:
        this = WebhookDelivery.id == delivery.id
        await session.exec(update(WebhookDelivery).where(this).values(values))
        found = await session.get(Webhook, hook.id, with_for_update=True)
        if is_accepted(answer):
            found.failing_since = None
        elif delivery.event is not WebhookEvent.PING:
            found.failing_since = found.failing_since or now
            # "410 Gone": they do not want it any more.
            if answer == "410" or found.failing_since < now - TOO_LONG:
                found.is_active = False
                logger.warning("The webhook %s is switched off: %s", hook.id, answer)
        await session.commit()


async def send_one(hook_id: uuid.UUID, delivery_id: uuid.UUID | None = None) -> str:
    """Empty: there is nothing to send."""
    claimed = await _claim(hook_id, delivery_id)
    if claimed is None:
        return ""
    hook, delivery = claimed
    answer = await _send(hook, delivery, delivery.body)
    await _remember(hook, delivery, answer)
    return answer


async def _send_all_of(hook_id: uuid.UUID, gate: asyncio.Semaphore, end: float) -> None:
    async with gate:
        failed = 0
        while failed < IN_A_ROW and time.monotonic() < end:
            try:
                answer = await send_one(hook_id)
            except Exception:
                logger.exception("The webhook %s", hook_id)
                return
            if not answer:
                return
            failed = 0 if is_accepted(answer) else failed + 1


async def deliver_due() -> None:
    async with AsyncSessionLocal() as session:
        statement = (
            select(Webhook.id)
            .join(WebhookDelivery, WebhookDelivery.webhook_id == Webhook.id)
            .join(Centre, Centre.id == Webhook.centre_id)
            .where(
                Webhook.is_active,
                Webhook.deleted_at.is_(None),
                Centre.is_active,
                WebhookDelivery.state == DeliveryState.WAITING,
                WebhookDelivery.next_try_at <= clock.now(),
            )
            .distinct()
        )
        hooks = (await session.exec(statement)).all()
    gate, end = asyncio.Semaphore(AT_ONCE), time.monotonic() + RUNS_FOR
    await asyncio.gather(*(_send_all_of(hook_id, gate, end) for hook_id in hooks))


async def forget_old(session: AsyncSession) -> None:
    """Names and phone numbers do not stay in the journal."""
    old = WebhookDelivery.created_at < clock.now() - KEPT
    await session.exec(delete(WebhookDelivery).where(old))
    await session.commit()
