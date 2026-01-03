import asyncio
import logging
from contextlib import asynccontextmanager

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from fastapi import FastAPI

scheduler = AsyncIOScheduler(timezone="Asia/Tashkent")


# Example async jobs
async def nightly_report():
    logging.info("Generating nightly report...")
    await asyncio.sleep(1)
    logging.info("Nightly report done.")


async def heartbeat():
    logging.info("Heartbeat tick")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup actions
    scheduler.start()
    logging.info("APScheduler started")
    try:
        scheduler.add_job(
            nightly_report,
            CronTrigger(hour=2, minute=0),
            id="nightly_report",
            replace_existing=True,
            coalesce=True,
        )
        # Interval: every 30 seconds
        scheduler.add_job(
            heartbeat,
            IntervalTrigger(seconds=30),
            id="heartbeat",
            replace_existing=True,
            coalesce=True,
        )

        scheduler.start()
        logging.info("APScheduler started")
        yield
    finally:
        # Shutdown actions
        scheduler.shutdown(wait=False)
        logging.info("APScheduler stopped")


app = FastAPI(lifespan=lifespan)


@app.get("/tasks/status")
async def get_tasks_status():
    jobs = scheduler.get_jobs()
    return {"jobs": [job.id for job in jobs]}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host="localhost",
        port=8000,
        reload=True,
        log_level="info",
    )
