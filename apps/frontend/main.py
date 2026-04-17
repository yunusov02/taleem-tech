from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse

from apps.types import UserTypes
from .config import templates
from .routes import views_router
from apps.auth.utils import get_current_user_jinja
from .utils import require_login, set_flash_message, get_flashed_messages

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
        context={
            "user": user,
            "messages": get_flashed_messages(request)
        }
    )


@views.get('/settings', response_class=HTMLResponse, name="settings")
@require_login
async def settings(request: Request, user: dict = None):

    if user['title'] == UserTypes.CEO or (user['title'] == UserTypes.MANAGER and user.get('branch_id')):        

        return templates.TemplateResponse(
            request=request,
            name="settings.html",
            context={"user": user}
        )
    
    set_flash_message(request, "You are not allowed!!!", "error")
    
    return RedirectResponse(
        url=request.url_for("home"),
        status_code=status.HTTP_303_SEE_OTHER
    )


