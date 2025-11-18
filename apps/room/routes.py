from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, status

from apps.auth.dependencies import RoleChecker
from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.errors import ResourceNotFound
from apps.room.utils import verify_room
from apps.types import UserTypes

from .models import Room
from .service import RoomService
from .schemas import RoomCreateSchema, RoomUpdateSchema, RoomReadSchema


router = APIRouter()


# This will be removed in production mode
@router.get("/", response_model=list[RoomReadSchema])
async def get_all_rooms(
    session: SessionDependency, commons: CommonParametersDependency
) -> list[RoomReadSchema] | None:

    rooms = await RoomService.get_all(session, commons)
    return rooms


@router.get(
    "/{room_id}", 
    response_model=RoomReadSchema,
    dependencies=[
        Depends(RoleChecker([UserTypes.CEO, UserTypes.MANAGER]))
    ]    
)
async def get_room_by_id(
    room_id: Annotated[str, Depends(verify_room)], 
    session: SessionDependency
) -> RoomReadSchema | None:

    room = await RoomService.get_by_id(room_id, session)

    if room is None:
        raise ResourceNotFound("Room")

    return room


@router.post(
    "/",
    response_model=RoomReadSchema, 
    status_code=status.HTTP_201_CREATED,
    dependencies=[
        Depends(RoleChecker([UserTypes.CEO, UserTypes.MANAGER]))
    ]    
)
async def create_room(
    room_data: RoomCreateSchema, session: SessionDependency
) -> RoomReadSchema | None:

    room = await RoomService.create(room_data, session)

    return room


@router.put(
    "/{room_id}", 
    response_model=RoomReadSchema, 
    status_code=status.HTTP_200_OK,    
    dependencies=[
        Depends(RoleChecker([UserTypes.CEO, UserTypes.MANAGER]))
    ]    
)
async def update_room(
    room_id: Annotated[str, Depends(verify_room)], 
    room_data: RoomUpdateSchema, 
    session: SessionDependency
) -> RoomReadSchema | None:

    room_to_update = await RoomService.update(room_id, room_data, session)

    if room_to_update is None:
        raise ResourceNotFound("Room")

    return room_to_update


@router.delete(
    "/{room_id}", 
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[
        Depends(RoleChecker([UserTypes.CEO, UserTypes.MANAGER]))
    ]
)
async def delete_room(
    room_id: Annotated[str, Depends(verify_room)], 
    session: SessionDependency
) -> None:

    room_to_delete = await RoomService.delete(room_id, session)

    if room_to_delete is None:
        raise ResourceNotFound("Room")
