from typing import Annotated

from fastapi import Depends, HTTPException, Path, status

from apps.auth.utils import get_current_active_user
from apps.dependencies import SessionDependency
from apps.room.service import RoomService
from apps.users.models import Users


async def verify_room(
    room_id: Annotated[str, Path()],
    current_user: Annotated[Users, Depends(get_current_active_user)],
    session: SessionDependency
):
    
    room = await RoomService.get_by_id(room_id, session)

    if not room:
        raise HTTPException(404, "Room Not Found")


    if str(room.branch.centre_id) != str(current_user.centre_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not allowed to access another service"
        )
    
    return room_id

