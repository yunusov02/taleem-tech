from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.db.commands import custom_select, custom_update, custom_delete
from apps.service import BaseService
from .models import Course
from .schemas import (
    CourseReadSchema,
    CourseUpdateSchema,
    CourseCreateSchema
)

class CourseService(BaseService[Course, CourseCreateSchema, CourseUpdateSchema]):

    model = Course
    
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
    async def get_courses_by_parent(
        cls, 
        parent_id: str, 
        session: SessionDependency, 
        commons: CommonParametersDependency
    ) -> list[Course] | None:
        
        statement = custom_select(Course, commons, Course.parent_id == parent_id)
        courses = await session.exec(statement)
        
        return courses.all()

