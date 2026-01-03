from typing import Annotated

from fastapi import Depends, HTTPException, Path, status

from src.apps.auth.utils import get_current_active_user
from src.apps.room.service import RoomService
from src.apps.users.models import Users
from src.core.dependencies import SessionDependency


async def verify_room(
    room_id: Annotated[str, Path()],
    current_user: Annotated[Users, Depends(get_current_active_user)],
    session: SessionDependency,
):

    room = await RoomService.get_by_id(room_id, session)

    if not room:
        raise HTTPException(404, "Room Not Found")

    if str(room.branch.centre_id) != str(current_user.centre_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not allowed to access another service",
        )

    return room_id
