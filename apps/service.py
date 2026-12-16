from typing import Any, Generic, Optional, Type, TypeVar

from sqlalchemy.exc import IntegrityError
from sqlmodel import SQLModel, select

from apps.db.commands import custom_delete, custom_select, custom_update
from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.errors import integrity_error

ModelType = TypeVar("ModelType", bound=SQLModel)  # Any SQLModel table
CreateSchema = TypeVar("CreateSchema", bound=SQLModel)
UpdateSchema = TypeVar("UpdateSchema", bound=SQLModel)


class BaseService(Generic[ModelType, CreateSchema, UpdateSchema]):
    model: Type[ModelType]  # to be set in subclass

    @classmethod
    async def get_all(
        cls,
        session: SessionDependency,
        commons: Optional[CommonParametersDependency] = None,
        *filters: Any,
    ) -> list[ModelType]:
        statement = custom_select(cls.model, commons, *filters)
        result = await session.exec(statement)
        return result.all()

    @classmethod
    async def get_by_id(
        cls, obj_id: Any, session: SessionDependency
    ) -> Optional[ModelType]:
        statement = select(cls.model).where(
            cls.model.id == obj_id, cls.model.deleted_at.is_(None)
        )
        result = await session.exec(statement)
        return result.first()

    @classmethod
    async def create(
        cls, obj_in: CreateSchema, session: SessionDependency
    ) -> ModelType:
        new_obj = cls.model(**obj_in.model_dump())
        session.add(new_obj)
        await cls._commit(session)
        await session.refresh(new_obj)
        return new_obj

    @classmethod
    async def update(
        cls, obj_id: Any, obj_in: UpdateSchema, session: SessionDependency
    ) -> Optional[ModelType]:
        """Change only the fields that were sent; the rest keep their value."""
        db_obj = await cls.get_by_id(obj_id, session)
        if not db_obj:
            return None

        for key, value in obj_in.model_dump(exclude_unset=True).items():
            setattr(db_obj, key, value)

        custom_update(db_obj)
        await cls._commit(session)
        await session.refresh(db_obj)
        return db_obj

    @classmethod
    async def delete(cls, obj_id: Any, session: SessionDependency) -> bool:
        db_obj = await cls.get_by_id(obj_id, session)
        if not db_obj:
            return False

        custom_delete(db_obj)
        await session.commit()
        return True

    @classmethod
    async def _commit(cls, session: SessionDependency) -> None:
        try:
            await session.commit()
        except IntegrityError as error:
            await session.rollback()
            raise integrity_error(cls.model.__name__, error) from error
