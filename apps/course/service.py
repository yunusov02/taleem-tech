import uuid

from fastapi import HTTPException, status
from sqlmodel import Sequence
from apps.centre.schemas import CentreReadSchema
from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.db.commands import custom_select, custom_update, custom_delete
from apps.group.groups.service import GroupService
from apps.service import BaseService
from .models import Course
from .schemas import (
    CentreCourses,
    ChildReadOnlyReadSchema,
    CourseReadSchema,
    CourseUpdateSchema,
    CourseCreateSchema,
)


class CourseService(BaseService[Course, CourseCreateSchema, CourseUpdateSchema]):

    model = Course

    @classmethod
    async def get_courses_by_centre(
        cls,
        centre_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
    ) -> list[CentreCourses] | None:

        statement = custom_select(Course, commons, Course.centre_id == centre_id)
        courses = await session.exec(statement)
        courses: Sequence[Course] = courses.all()

        parents: list[Course] = []
        centre_courses: dict[uuid.UUID, list[Course]] = {}

        for course in courses:
            if course.parent_id is None:
                parents.append(course)
                centre_courses[course.id] = []

        for course in courses:
            if course.parent_id in centre_courses.keys():
                centre_courses[course.parent_id].append(course)

        response: list[CentreCourses] = []

        for parent in parents:
            children = centre_courses.get(parent.id, [])

            centre_obj = CentreCourses(
                id=parent.id,
                name=parent.name,
                centre=parent.centre,
                childs=[
                    ChildReadOnlyReadSchema.model_validate(child) for child in children
                ],
            )

            response.append(centre_obj)

        return response

    @classmethod
    async def get_courses_by_parent(
        cls,
        parent_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
    ) -> list[Course] | None:

        statement = custom_select(Course, commons, Course.parent_id == parent_id)
        courses = await session.exec(statement)

        return courses.all()
    

    @classmethod
    async def get_course_by_centre_mixed(
        cls,
        centre_id: str,
        session: SessionDependency
    ) -> list[Course] | None:
        
        statement = custom_select(Course, None, Course.centre_id == centre_id)

        courses = await session.exec(statement)
        return courses.all()
    
    @classmethod
    async def delete(
        cls,
        course_id: str,
        session: SessionDependency
    ) -> bool:
        
        groups = await GroupService.get_groups_by_course(course_id, session, None)

        if len(groups) > 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This course has groups"
            )
        
        return await super().delete(course_id, session)
    


