"""Background work: `make worker`."""

import asyncio
import logging

from celery import Celery
from celery.schedules import crontab
from sqlmodel import select

import apps.models  # noqa: F401  (relationships refer to each other by name)
from apps.centre.models import Centre
from apps.db.session import AsyncSessionLocal, Scope, engine, enter_centre
from apps.lessons.planner import plan_centre
from apps.monitoring import start_monitoring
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
    },
)


async def plan_all() -> None:
    """Every active centre by itself: a problem in one does not stop the others."""
    async with AsyncSessionLocal() as session:
        centres = (await session.exec(select(Centre.id).where(Centre.is_active))).all()
    for centre_id in centres:
        try:
            async with AsyncSessionLocal() as session:
                await enter_centre(session, Scope(centre_id))
                await plan_centre(session)
        except Exception:
            logger.exception("Lessons of the centre %s were not planned", centre_id)


async def _run(job) -> None:
    try:
        await job()
    finally:
        await engine.dispose()  # connections belong to the event loop of this run


@worker.task
def plan_lessons() -> None:
    asyncio.run(_run(plan_all))
