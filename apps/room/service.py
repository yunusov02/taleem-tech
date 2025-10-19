from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException, status

from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.db.commands import custom_select, custom_delete, custom_update
from apps.service import BaseService

from .models import Room
from .schemas import (
    RoomCreateSchema,
    RoomOnlyReadSchema,
    RoomReadSchema,
    RoomUpdateSchema,
)


class RoomService(BaseService[Room, RoomCreateSchema, RoomUpdateSchema]):

    model = Room

    @classmethod
    async def get_rooms_by_branch(
        cls,
        branch_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
    ) -> list[RoomOnlyReadSchema] | None:

        statement = custom_select(Room, commons, Room.branch_id == branch_id)
        rooms = await session.exec(statement)
        return rooms.all()
