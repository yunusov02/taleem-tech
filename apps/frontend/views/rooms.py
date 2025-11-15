from fastapi import APIRouter, Depends, Request, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi import Query

from apps.auth.utils import get_current_user_jinja
from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.frontend.forms.core import RoomCreateForm
from apps.frontend.utils import require_login, set_flash_message, get_flashed_messages
from apps.room.schemas import RoomCreateSchema
from apps.room.service import RoomService

from ..config import templates


room_router = APIRouter()


@room_router.get("/rooms", response_class=HTMLResponse, name="room:room-list")
@require_login
async def get_rooms(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    user: dict = None
):

    if user.get('branch_id') is None:
        set_flash_message(request, "You should be employee some branch", 'error')
        return RedirectResponse(url=request.url_for("settings"),
                                status_code=status.HTTP_303_SEE_OTHER)
    
    rooms = await RoomService.get_rooms_by_branch(user['branch_id'], session, commons)

    form = RoomCreateForm()

    return templates.TemplateResponse(
        request=request,
        name="core/room_list.html",
        context={
            "rooms": rooms,
            "user": user,
            "form": form,
            "item": "Room",
            "messages": get_flashed_messages(request)
        }
    )


@room_router.post("/rooms/create", response_class=HTMLResponse, name="room:room-create")
async def create_room(
    request: Request,
    session: SessionDependency,
    user: dict = Depends(get_current_user_jinja)
):
    if isinstance(user, RedirectResponse):
        return user
    

    if user.get('branch_id') is None:
        set_flash_message(request, "You should be employee some branch", 'error')
        return RedirectResponse(url=request.url_for("settings"),
                                status_code=status.HTTP_303_SEE_OTHER)

    
    form = RoomCreateForm(await request.form())

    if form.validate():
        
        room_data = RoomCreateSchema.model_validate({
            "name": form.name.data,
            "capacity": form.capacity.data,
            "branch_id": user['branch_id']
        })

        new_room = await RoomService.create(room_data, session)

        set_flash_message(request, "New Room created", "info")
    else:
        set_flash_message(request, "We can't validate room data", "error")
    
    return RedirectResponse(
        url=request.url_for("room:room-list"),
        status_code=status.HTTP_303_SEE_OTHER
    )

