from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse

from src.apps.auth.utils import get_current_user_jinja
from src.apps.room.schemas import RoomCreateSchema
from src.apps.room.service import RoomService
from src.core.dependencies import CommonParametersDependency, SessionDependency
from src.core.types import UserTypes
from src.frontend.forms.core import RoomCreateForm
from src.frontend.utils import (
    check_user,
    get_flashed_messages,
    require_login,
    set_flash_message,
)

from ..config import templates

room_router = APIRouter()


@room_router.get("/", response_class=HTMLResponse, name="room:room-list")
@require_login(roles=[UserTypes.MANAGER])
async def get_rooms(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    user: dict = None,
):

    if user.get("branch_id") is None:
        set_flash_message(request, "You should be employee some branch", "error")
        return RedirectResponse(
            url=request.url_for("settings"), status_code=status.HTTP_303_SEE_OTHER
        )

    rooms = await RoomService.get_rooms_by_branch(user["branch_id"], session, commons)

    form = RoomCreateForm()

    return templates.TemplateResponse(
        request=request,
        name="rooms/room_list.html",
        context={
            "rooms": rooms,
            "user": user,
            "form": form,
            "item": "Room",
            "messages": get_flashed_messages(request),
        },
    )


@room_router.post("/create", response_class=HTMLResponse, name="room:room-create")
@require_login(roles=[UserTypes.MANAGER])
async def create_room(
    request: Request,
    session: SessionDependency,
    user: dict = Depends(get_current_user_jinja),
):
    if isinstance(user, RedirectResponse):
        return user

    if user.get("branch_id") is None:
        set_flash_message(request, "You should be employee some branch", "error")
        return RedirectResponse(
            url=request.url_for("settings"), status_code=status.HTTP_303_SEE_OTHER
        )

    form = RoomCreateForm(await request.form())

    if form.validate():

        room_data = RoomCreateSchema.model_validate(
            {
                "name": form.name.data,
                "capacity": form.capacity.data,
                "branch_id": user["branch_id"],
            }
        )

        new_room = await RoomService.create(room_data, session)

        set_flash_message(request, "New Room created", "info")
    else:
        set_flash_message(request, "We can't validate room data", "error")

    return RedirectResponse(
        url=request.url_for("room:room-list"), status_code=status.HTTP_303_SEE_OTHER
    )


@room_router.get(
    "/delete/{room_id}", response_class=HTMLResponse, name="room:room-delete"
)
@require_login(roles=[UserTypes.MANAGER])
async def delete_room(
    request: Request, session: SessionDependency, room_id: str, user: dict = None
):
    try:
        room_to_delete = await RoomService.delete(room_id, session)

        if room_to_delete:
            set_flash_message(request, "Room successfully deleted", "success")
    except HTTPException as ex:
        set_flash_message(request, ex.detail, "error")

    return RedirectResponse(url=request.url_for("room:room-list"), status_code=303)


@room_router.api_route(
    "/edit/{room_id}",
    methods=["GET", "POST"],
    response_class=HTMLResponse,
    name="room:room-edit",
)
@require_login(roles=[UserTypes.MANAGER])
async def edit_room(
    request: Request,
    session: SessionDependency,
    room_id: str,
    user: dict = Depends(get_current_user_jinja),
):
    check_user(request, user, "home", [UserTypes.MANAGER])

    room = await RoomService.get_by_id(room_id, session)

    if not room:
        set_flash_message(request, "Room not Found", "error")
        return RedirectResponse(url=request.url_for("room:room-list"), status_code=303)

    if request.method == "GET":
        form = RoomCreateForm(obj=room)
    else:
        form = RoomCreateForm(await request.form())

    if request.method == "POST" and form.validate():

        try:
            room_data = RoomCreateSchema.model_validate(
                {
                    "name": form.name.data,
                    "capacity": form.capacity.data,
                    "branch_id": user["branch_id"],
                }
            )

            room_to_delete = await RoomService.update(room.id, room_data, session)
            set_flash_message(request, "Room updated Successfully", "success")
            return RedirectResponse(
                url=request.url_for("room:room-list"), status_code=303
            )
        except HTTPException as ex:
            set_flash_message(request, ex.detail, "error")

    return templates.TemplateResponse(
        request=request,
        name="rooms/room_edit.html",
        context={
            "form": form,
            "user": user,
            "item": "Room",
            "room": room,
            "messages": get_flashed_messages(request),
        },
    )
