from fastapi import APIRouter, status

from apps.auth.dependencies import MANAGEMENT
from apps.auth.tenancy import OwnedRoom, TenantDependency
from apps.branch.models import Branch
from apps.dependencies import CommonParametersDependency, SessionDependency

from .models import Room
from .schemas import RoomCreateSchema, RoomReadSchema, RoomUpdateSchema
from .service import RoomService

router = APIRouter(dependencies=[MANAGEMENT])


@router.get("/", response_model=list[RoomReadSchema])
async def get_all_rooms(
    session: SessionDependency,
    commons: CommonParametersDependency,
    tenant: TenantDependency,
):
    return await RoomService.get_all(session, commons, tenant.owns(Room))


@router.get("/{room_id}", response_model=RoomReadSchema)
async def get_room_by_id(room: OwnedRoom):
    return room


@router.post("/", response_model=RoomReadSchema, status_code=status.HTTP_201_CREATED)
async def create_room(
    room_data: RoomCreateSchema,
    session: SessionDependency,
    tenant: TenantDependency,
):
    await tenant.check((Branch, room_data.branch_id))
    return await RoomService.create(room_data, session)


@router.put("/{room_id}", response_model=RoomReadSchema)
async def update_room(
    room: OwnedRoom, room_data: RoomUpdateSchema, session: SessionDependency
):
    return await RoomService.update(room.id, room_data, session)


@router.delete("/{room_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_room(room: OwnedRoom, session: SessionDependency) -> None:
    await RoomService.delete(room.id, session)
