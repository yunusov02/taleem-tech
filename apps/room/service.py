from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException, status

from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.db.commands import custom_select, custom_delete, custom_update


from .models import Room
from .schemas import (
    RoomCreateSchema,
    RoomReadSchema,
    RoomUpdateSchema
)


class RoomService:    
    @classmethod
    async def get_all_rooms(
        cls, 
        session: SessionDependency, 
        commons: CommonParametersDependency
    ) -> list[Room]:
        statement = custom_select(Room, commons)
        rooms = await session.exec(statement)
        return rooms.all()
    

    @classmethod
    async def get_room_by_id(
        cls, 
        room_id: str, 
        session: SessionDependency
    ) -> Room | None:

        statement = custom_select(Room, Room.id == room_id)
        room = await session.exec(statement)
        return room.first()
    

    @classmethod
    async def get_rooms_by_branch(
        cls, 
        branch_id: str, 
        session: SessionDependency, 
        commons: CommonParametersDependency
    ) -> list[Room] | None:
        
        statement = custom_select(Room, commons, Room.branch_id == branch_id)
        rooms = await session.exec(statement)
        return rooms.all()
    
    
    @classmethod
    async def create_room(
        cls, 
        room_data: RoomCreateSchema, 
        session: SessionDependency
    ) -> Room | None:
        
        room_data_dict = room_data.model_dump()
        new_room = Room(**room_data_dict)

        try:
            session.add(new_room)
            await session.commit()
            await session.refresh(new_room)
        except IntegrityError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Name is empty or Branch does not exist"
            )
        
        return new_room

    
    @classmethod
    async def update_room(
        cls, 
        room_id: str, 
        room_data: RoomUpdateSchema, 
        session: SessionDependency
    ) -> Room | None:
        
        room_data_dict = room_data.model_dump()

        room_to_update = await cls.get_room_by_id(room_id, session)

        if room_to_update is None:
            return None

        for key, value in room_data_dict.items():
            setattr(room_to_update, key, value)

        custom_update(room_to_update)
        await session.commit()

        return room_to_update 
    
    
    @classmethod
    async def delete_room(
        cls, 
        room_id: str, 
        session: SessionDependency
    ) -> dict | None:
    
        room_to_delete = await cls.get_room_by_id(room_id, session)

        if room_to_delete is None:
            return None
        
        custom_delete(room_to_delete)
        await session.commit()

        return {}

