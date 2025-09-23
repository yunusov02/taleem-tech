from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError

from .models import Centre
from apps.branch.models import Branch
from apps.course.models import Course
from apps.db.commands import custom_delete, custom_select, custom_update
from apps.dependencies import SessionDependency, CommonParametersDependency

from .schemas import (
    CentreCreateSchema, 
    CentreUpdateSchema, 
    CentreReadSchema
)


class CentreService:

    @classmethod
    async def get_all_centres(
        cls, 
        session: SessionDependency, 
        commons: CommonParametersDependency
    ) -> list[Centre]:
        
        statement = custom_select(Centre, commons)
        centres = await session.exec(statement)
        return centres.all()


    @classmethod
    async def get_centre_by_id(
        cls, 
        centre_id: str, 
        session: SessionDependency
    ) -> Centre | None:
        
        statement = custom_select(Centre, None, Centre.id == centre_id)
        centre = await session.exec(statement)
        return centre.first()


    @classmethod
    async def create_centre(
        cls, 
        centre: CentreCreateSchema, 
        session: SessionDependency
    ) -> Centre:

        centre_data = centre.model_dump()

        new_centre = Centre(**centre_data)

        try:
            session.add(new_centre)
            await session.commit()
            await session.refresh(new_centre)
        except IntegrityError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="The Centre name should be UNIQUE"
            )

        return new_centre
    

    @classmethod
    async def update_centre(
        cls, 
        centre_id: str,  
        centre_data: CentreUpdateSchema, 
        session: SessionDependency
    ) -> Centre | None:
        
        centre_to_update = await cls.get_centre_by_id(centre_id, session)

        if not centre_to_update:
            return None

        centre_data_dict = centre_data.model_dump()

        for key, value in centre_data_dict.items():
            setattr(centre_to_update, key, value)

        custom_update(centre_to_update)
        await session.commit()

        return centre_to_update
    

    @classmethod
    async def delete_centre(
        cls, 
        centre_id: str, 
        session: SessionDependency
    ) -> dict | None:

        centre_to_delete = await cls.get_centre_by_id(centre_id, session)

        if not centre_to_delete:
            return None
        
        custom_delete(centre_to_delete)
        await session.commit()

        return {}
