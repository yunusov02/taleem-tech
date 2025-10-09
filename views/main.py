import os
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from .config import templates

from .routes import views_router

views = APIRouter()


views.include_router(views_router)


# print("\n\n\n",  os.path.join(os.path.join(BASE_DIR, '..'), 'static'))

@views.get('/', response_class=HTMLResponse)
async def base(request: Request):
    
    return templates.TemplateResponse(
        request=request,
        name="admins/base.html",
    )



