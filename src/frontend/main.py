from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse

from src.core.types import UserTypes

from .config import templates
from .routes import views_router
from .utils import get_flashed_messages, require_login, set_flash_message

views = APIRouter()


views.include_router(views_router)


@views.get("/", response_class=HTMLResponse)
async def base(request: Request):

    return templates.TemplateResponse(
        request=request,
        name="landing.html",
    )


@views.get("/home", response_class=HTMLResponse, name="home")
@require_login(roles=None)
async def home(request: Request, user: dict = None):

    return templates.TemplateResponse(
        request=request,
        name="base.html",
        context={"user": user, "messages": get_flashed_messages(request)},
    )


@views.get("/settings", response_class=HTMLResponse, name="settings")
@require_login(roles=[UserTypes.CEO, UserTypes.MANAGER])
async def settings(request: Request, user: dict = None):


    return templates.TemplateResponse(
        request=request, name="settings.html", context={"user": user}
    )
