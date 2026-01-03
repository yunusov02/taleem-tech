from contextlib import asynccontextmanager
from datetime import datetime

from apscheduler.schedulers.background import (
    BackgroundScheduler,
)  # runs tasks in the background
from apscheduler.triggers.cron import (
    CronTrigger,
)  # allows us to specify a recurring time for execution
from fastapi import FastAPI


# The task to run
def my_daily_task():
    print(f"Task is running at {datetime.now()}")
    # ... additional task code goes here ...


# Set up the scheduler
scheduler = BackgroundScheduler()
trigger = CronTrigger(hour=10, minute=6)  # midnight every day
scheduler.add_job(my_daily_task, trigger)
scheduler.start()

app = FastAPI()


# Ensure the scheduler shuts down properly on application exit.
@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    scheduler.shutdown()


@app.get("/")
def read_root():
    return {"message": "FastAPI with APScheduler Demo"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
