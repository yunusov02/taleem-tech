from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from .config import templates
from .routes import views_router
from apps.auth.utils import get_current_user_jinja
from .utils import require_login

views = APIRouter()


views.include_router(views_router)



@views.get('/', response_class=HTMLResponse)
async def base(request: Request):
    
    return templates.TemplateResponse(
        request=request,
        name="landing.html",
    )



@views.get("/home", response_class=HTMLResponse, name="home")
@require_login
async def home(request: Request, user: dict = None):

    return templates.TemplateResponse(
        request=request,
        name="base.html", 
        context={"user": user}
    )


@views.get('/settings', response_class=HTMLResponse, name="settings")
@require_login
async def settings(request: Request, user: dict = None):

    return templates.TemplateResponse(
        request=request,
        name="settings.html",
        context={"user": user}
    )

