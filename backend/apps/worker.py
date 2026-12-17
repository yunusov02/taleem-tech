"""Background work: `make worker`."""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from celery import Celery
from celery.schedules import crontab
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

import apps.models  # noqa: F401  (relationships refer to each other by name)
from apps.analytics.backtest import check_risks
from apps.analytics.compare import compare_centres
from apps.brand.service import check_all as check_domains_all
from apps.calls import exchange
from apps.calls.service import retell as retell_exchange
from apps.centre.models import Centre
from apps.db.session import AsyncSessionLocal, Scope, engine, enter_centre
from apps.enrollment import freezing
from apps.enrollment.discounts import give_siblings
from apps.homes.service import forget_former
from apps.lessons.planner import plan_centre
from apps.messaging.channels import has_sms, has_telegram
from apps.messaging.sender import send_due
from apps.messaging.triggers import Collector
from apps.messaging.webpush import has_push
from apps.monitoring import start_monitoring
from apps.online.gateway import close_abandoned
from apps.open.delivery import deliver_due, forget_old
from apps.settings import settings

start_monitoring()

logger = logging.getLogger(__name__)

worker = Celery("tizm", broker=f"{settings.redis_url}/1")
worker.conf.update(
    timezone="Asia/Tashkent",
    task_ignore_result=True,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "plan-lessons": {
            "task": "apps.worker.plan_lessons",
            "schedule": crontab(hour=0, minute=10),
        },
        "refresh-places": {
            "task": "apps.worker.refresh_places",
            "schedule": crontab(hour=0, minute=30),
        },
        "check-risks": {
            "task": "apps.worker.check_the_risks",
            "schedule": crontab(day_of_week="mon", hour=4, minute=40),
        },
        "close-abandoned-payments": {
            "task": "apps.worker.close_abandoned_payments",
            "schedule": crontab(hour=3, minute=20),
        },
        "check-domains": {
            "task": "apps.worker.check_domains",
            "schedule": crontab(minute="*/10"),
            "options": {"expires": 500},
        },
        "tell-exchange": {
            "task": "apps.worker.tell_exchange",
            "schedule": crontab(minute="*/5"),
            "options": {"expires": 250},
        },
        "forget-deliveries": {
            "task": "apps.worker.forget_deliveries",
            "schedule": crontab(hour=3, minute=50),
        },
        "deliver-webhooks": {
            "task": "apps.worker.deliver_webhooks",
            "schedule": crontab(),
            "options": {"expires": 50},
        },
        "send-messages": {
            "task": "apps.worker.send_messages",
            "schedule": crontab(),  # every minute
            # After a break there is no need to make up for the missed runs.
            "options": {"expires": 50},
        },
    },
)


async def for_each_centre(job: Callable[[AsyncSession, Centre], Awaitable]) -> None:
    """Every active centre by itself: a problem in one does not stop the others."""
    async with AsyncSessionLocal() as session:
        centres = (await session.exec(select(Centre).where(Centre.is_active))).all()
    for centre in centres:
        try:
            async with AsyncSessionLocal() as session:
                await enter_centre(session, Scope(centre.id))
                await job(session, centre)
        except Exception:
            logger.exception("%s failed for the centre %s", job.__name__, centre.id)


async def _plan(session: AsyncSession, centre: Centre) -> None:
    await plan_centre(session)


async def plan_all() -> None:
    await for_each_centre(_plan)


async def _refresh(session: AsyncSession, centre: Centre) -> None:
    await freezing.refresh(session)
    await session.commit()
    await give_siblings(session)
    await forget_former(session)


async def refresh_all() -> None:
    await for_each_centre(_refresh)


async def _check(session: AsyncSession, centre: Centre) -> None:
    await check_risks(session, centre.id)


async def check_all() -> None:
    await for_each_centre(_check)


async def check_and_compare() -> None:
    await check_all()
    await compare_centres()


async def _close(session: AsyncSession, centre: Centre) -> None:
    await close_abandoned(session)


async def close_all() -> None:
    await for_each_centre(_close)


async def _forget(session: AsyncSession, centre: Centre) -> None:
    await forget_old(session)


async def forget_all() -> None:
    await for_each_centre(_forget)


async def _retell(session: AsyncSession, centre: Centre) -> None:
    await retell_exchange(session)


async def retell_all() -> None:
    if exchange.is_on():
        await for_each_centre(_retell)


async def _collect(session: AsyncSession, centre: Centre) -> None:
    await Collector(session, centre).collect()
    await session.commit()


async def send_all() -> None:
    if not (has_telegram() or has_push() or has_sms()):
        return  # nothing would leave the queue
    await for_each_centre(_collect)
    await send_due()


async def _run(job) -> None:
    try:
        await job()
    finally:
        await engine.dispose()  # connections belong to the event loop of this run


@worker.task
def plan_lessons() -> None:
    asyncio.run(_run(plan_all))


@worker.task
def refresh_places() -> None:
    asyncio.run(_run(refresh_all))


@worker.task
def check_the_risks() -> None:
    asyncio.run(_run(check_and_compare))


@worker.task
def close_abandoned_payments() -> None:
    asyncio.run(_run(close_all))


@worker.task
def check_domains() -> None:
    asyncio.run(_run(check_domains_all))


@worker.task
def deliver_webhooks() -> None:
    asyncio.run(_run(deliver_due))


@worker.task
def tell_exchange() -> None:
    asyncio.run(_run(retell_all))


@worker.task
def forget_deliveries() -> None:
    asyncio.run(_run(forget_all))


@worker.task
def send_messages() -> None:
    asyncio.run(_run(send_all))
