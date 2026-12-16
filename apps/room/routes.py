import uuid
from typing import Annotated

from fastapi import APIRouter, status
from sqlalchemy.orm import joinedload
from sqlmodel import select

from apps.auth.permissions import Permission
from apps.auth.tenancy import EVERYBODY, TenantDependency, can, owned
from apps.branch.models import Branch
from apps.crud import PageParameters, apply, matches, paginate, save, soft_delete
from apps.errors import conflict
from apps.group.models import GroupTime
from apps.group.schedule import in_use
from apps.room.models import Room
from apps.room.schemas import RoomInput, RoomRead, RoomUpdate
from apps.schemas import Page

router = APIRouter()

MANAGE = can(Permission.ROOMS_MANAGE)
OwnedRoom = Annotated[Room, owned(Room, "room_id", joinedload(Room.branch))]


@router.get("", response_model=Page[RoomRead], dependencies=[EVERYBODY])
async def list_rooms(
    tenant: TenantDependency, page: PageParameters, branch_id: uuid.UUID | None = None
):
    statement = (
        tenant.select(Room)
        .where(*matches(page.q, Room.name))
        .options(joinedload(Room.branch))
    )
    if branch_id is not None:
        statement = statement.where(Room.branch_id == branch_id)
    return await paginate(tenant.session, statement, page, Room.name, Room.id)


@router.get("/{room_id}", response_model=RoomRead, dependencies=[EVERYBODY])
async def get_room(room: OwnedRoom):
    return room


@router.post(
    "",
    response_model=RoomRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[MANAGE],
)
async def create_room(data: RoomInput, tenant: TenantDependency):
    branch = await tenant.get(Branch, data.branch_id)
    room = Room(**data.model_dump())
    room.branch = branch
    await save(tenant.session, room)
    return room


@router.patch("/{room_id}", response_model=RoomRead, dependencies=[MANAGE])
async def update_room(room: OwnedRoom, data: RoomUpdate, tenant: TenantDependency):
    apply(room, data)
    await save(tenant.session, room)
    return room


@router.delete(
    "/{room_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[MANAGE]
)
async def delete_room(room: OwnedRoom, tenant: TenantDependency) -> None:
    statement = select(GroupTime.id).where(GroupTime.room_id == room.id, *in_use())
    if (await tenant.session.exec(statement.limit(1))).first():
        raise conflict("The room is still in the schedule of a group")
    await soft_delete(tenant.session, room)
