from fastapi import APIRouter, HTTPException, status

from apps.dependencies import SessionDependency, CommonParametersDependency

from .models import Room
from .service import RoomService
from .schemas import (
    RoomCreateSchema,
    RoomUpdateSchema,
    RoomReadSchema
)


router = APIRouter()


@router.get("/", response_model=list[RoomReadSchema])
async def get_all_rooms(
    session: SessionDependency, 
    commons: CommonParametersDependency
) -> list[RoomReadSchema] | None:
    
    rooms = await RoomService.get_all_rooms(session, commons)
    return rooms


@router.get("/{room_id}", response_model=RoomReadSchema)
async def get_room_by_id(
    room_id: str,
    session: SessionDependency
) -> RoomReadSchema | None:
    
    room = await RoomService.get_room_by_id(room_id, session)

    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="The Room not found"
        )

    return room


@router.post(
    "/", 
    response_model=RoomReadSchema, 
    status_code=status.HTTP_201_CREATED
)
async def create_room(
    room_data: RoomCreateSchema, 
    session: SessionDependency
) -> RoomReadSchema | None:

    room = await RoomService.create_room(room_data, session)

    return room


@router.put(
    "/{room_id}", 
    response_model=RoomReadSchema, 
    status_code=status.HTTP_200_OK
)
async def update_room(
    room_id: str, 
    room_data: RoomUpdateSchema, 
    session: SessionDependency
) -> RoomReadSchema | None:
    
    room_to_update = await RoomService.update_room(room_id, room_data, session)

    if room_to_update is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="The Room not found"
        )

    return room_to_update


@router.delete("/{room_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_room(
    room_id: str, 
    session: SessionDependency
) -> None:

    room_to_delete = await RoomService.delete_room(room_id, session)

    if room_to_delete is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="The Room not found"
        )

