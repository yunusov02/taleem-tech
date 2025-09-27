from typing import Generic, TypeVar, Type, Optional, Any
from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import SQLModel, select
from apps.db.commands import custom_delete, custom_select, custom_update
from apps.dependencies import SessionDependency, CommonParametersDependency

ModelType = TypeVar("ModelType", bound=SQLModel)  # Any SQLModel table
CreateSchema = TypeVar("CreateSchema", bound=SQLModel)
UpdateSchema = TypeVar("UpdateSchema", bound=SQLModel)


class BaseService(Generic[ModelType, CreateSchema, UpdateSchema]):
    model: Type[ModelType]  # to be set in subclass

    @classmethod
    async def get_all(
        cls,
        session: SessionDependency,
        commons: Optional[CommonParametersDependency] = None
    ) -> list[ModelType]:
        statement = custom_select(cls.model, commons)
        result = await session.exec(statement)
        return result.all()

    @classmethod
    async def get_by_id(
        cls,
        obj_id: Any,
        session: SessionDependency
    ) -> Optional[ModelType]:
        statement = select(cls.model).where(cls.model.id == obj_id)
        result = await session.exec(statement)
        return result.first()

    @classmethod
    async def create(
        cls,
        obj_in: CreateSchema,
        session: SessionDependency
    ) -> ModelType:
        new_obj = cls.model(**obj_in.model_dump())
        try:
            session.add(new_obj)
            await session.commit()
            await session.refresh(new_obj)
        except IntegrityError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"{cls.model.__name__} violates unique constraint"
            )
        return new_obj

    @classmethod
    async def update(
        cls,
        obj_id: Any,
        obj_in: UpdateSchema,
        session: SessionDependency
    ) -> Optional[ModelType]:
        db_obj = await cls.get_by_id(obj_id, session)
        if not db_obj:
            return None

        update_data = obj_in.model_dump()
        for key, value in update_data.items():
            setattr(db_obj, key, value)

        custom_update(db_obj)
        await session.commit()
        await session.refresh(db_obj)
        return db_obj

    @classmethod
    async def delete(
        cls,
        obj_id: Any,
        session: SessionDependency
    ) -> bool:
        db_obj = await cls.get_by_id(obj_id, session)
        if not db_obj:
            return False

        custom_delete(db_obj)
        await session.commit()
        return True
