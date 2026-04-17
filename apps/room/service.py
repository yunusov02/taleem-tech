from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException, status

from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.db.commands import custom_select, custom_delete, custom_update
from apps.group.groups.service import GroupService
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
    

    @classmethod
    async def delete(
        cls,
        room_id: str,
        session: SessionDependency
    ) -> bool:
        
        groups = await GroupService.get_groups_by_room(room_id, session, None)

        if len(groups) > 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This room has groups"
            )
        
        return await super().delete(room_id, session)
    
