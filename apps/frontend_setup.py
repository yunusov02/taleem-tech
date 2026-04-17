from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from apps.frontend.main import views


def frontend_setup(app: FastAPI):
    app.mount("/static", StaticFiles(directory="apps/frontend/static"), name="static")
    app.include_router(views, include_in_schema=False)

