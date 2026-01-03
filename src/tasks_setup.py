from contextlib import asynccontextmanager

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import FastAPI

from src.apps.lessons.service import LessonsService, LessonStudentService
from src.core.dependencies import get_session

# paid students for unpaid lessons
# create todays lessons for all branches
# add task for todays salaries payment


def add_all_tasks(scheduler: AsyncIOScheduler):

    # Generate today's lessons for all branches

    async def generate_todays_lesson():
        async for session in get_session():
            await LessonsService.generate_lesson_day(session)

    scheduler.add_job(
        func=generate_todays_lesson,
        trigger=CronTrigger(hour=1, minute=0),  # At 01:00 AM every day
        id="todays_lessons_generation",
        replace_existing=True,
        misfire_grace_time=None,
        coalesce=False,
    )

    async def pay_unpaid_lessons():
        async for session in get_session():
            await LessonStudentService.pay_for_unpaid_lessons(session)

    scheduler.add_job(
        func=pay_unpaid_lessons,
        trigger=CronTrigger(hour=1, minute=20),  # At 01:20 AM every day
        id="pay_unpaid_lessons",
        replace_existing=True,
        misfire_grace_time=None,
        coalesce=False,
    )

    async def pay_salaries():
        async for session in get_session():
            from src.apps.finance.service import SalaryService
            await SalaryService.pay_salaries(session)

    scheduler.add_job(
        func=pay_salaries,
        trigger=CronTrigger(hour=18, minute=55),
        id="pay_salaries",
        replace_existing=True,
        misfire_grace_time=None,
        coalesce=False,
    )


def start_scheduler(app: FastAPI):

    scheduler = AsyncIOScheduler()

    # scheduled tasks
    add_all_tasks(scheduler)

    # start the scheduler
    scheduler.start()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        scheduler.shutdown()

    app.router.lifespan_context = lifespan
