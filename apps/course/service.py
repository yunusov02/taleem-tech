from fastapi import HTTPException, status
from sqlmodel import select
from sqlalchemy.exc import IntegrityError

from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.db.commands import custom_select, custom_update, custom_delete

from .models import Course
from .schemas import (
    CourseReadSchema,
    CourseUpdateSchema,
    CourseCreateSchema
)

class CourseService:

    @classmethod
    async def get_all_courses(
        cls, 
        session: SessionDependency, 
        commons: CommonParametersDependency
    ) -> list[Course]:
        
        statement = custom_select(Course, commons)

        courses = await session.exec(statement)
        return courses.all()
    
    @classmethod
    async def get_courses_by_centre(
        cls, 
        centre_id: str, 
        session: SessionDependency, 
        commons: CommonParametersDependency
    ) -> list[Course] | None:
        
        statement = custom_select(Course, commons, Course.centre_id == centre_id)
        courses = await session.exec(statement)
        return courses.all()
    
    @classmethod
    async def get_course_by_id(
        cls, 
        course_id: str, 
        session: SessionDependency
    ) -> Course | None:
    
        statement = custom_select(Course, None, Course.id == course_id)
        course = await session.exec(statement)

        return course.first()
        
    @classmethod
    async def get_courses_by_parent(
        cls, 
        parent_id: str, 
        session: SessionDependency, 
        commons: CommonParametersDependency
    ) -> list[Course] | None:
        
        statement = custom_select(Course, commons, Course.parent_id == parent_id)
        courses = await session.exec(statement)
        
        return courses.all()
    
    @classmethod
    async def create_course(
        cls, 
        course_data: CourseCreateSchema, 
        session: SessionDependency
    ) -> Course | None:
        
        course_data_dict = course_data.model_dump()

        new_course = Course(**course_data_dict)

        try:
            session.add(new_course)
            await session.commit()
            await session.refresh(new_course)
        except IntegrityError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="There was an error while creating Course"
            )
        
        return new_course
    
    @classmethod
    async def update_course(
        cls,
        course_id: str, 
        course_data: CourseUpdateSchema, 
        session: SessionDependency
    ) -> Course | None:
        
        course_to_update = await cls.get_course_by_id(course_id, session)

        if course_to_update is None:
            return None

        course_data_dict = course_data.model_dump()

        for key, value in course_data_dict.items():
            setattr(course_to_update, key, value)
        
        custom_update(course_to_update)
        session.commit()

        return course_to_update

    @classmethod    
    async def delete_course(
        cls, 
        course_id: str, 
        session: SessionDependency
    ) -> dict | None:
        
        course_to_delete = await cls.get_course_by_id(course_id, session)

        if course_to_delete is None:
            return None
        
        custom_delete(course_to_delete)
        session.commit()
        
        return {}

