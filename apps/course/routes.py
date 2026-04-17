from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, status

from apps.auth.dependencies import RoleChecker
from apps.course.utils import verify_course
from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.errors import ResourceNotFound
from apps.types import UserTypes

from .service import CourseService
from .schemas import CourseCreateSchema, CourseReadSchema, CourseUpdateSchema

router = APIRouter()


@router.get(
    "/childs/{course_id}", 
    response_model=list[CourseReadSchema],
    dependencies=[
        Depends(RoleChecker([UserTypes.CEO, UserTypes.MANAGER]))
    ]
)
async def get_course_childs(
    course_id: Annotated[str, Depends(verify_course)], 
    session: SessionDependency, 
    commons: CommonParametersDependency
) -> list[CourseReadSchema] | None:

    courses = await CourseService.get_courses_by_parent(course_id, session, commons)
    return courses


@router.post(
    "/", 
    response_model=CourseReadSchema, 
    status_code=status.HTTP_201_CREATED,
    dependencies=[
        Depends(RoleChecker([UserTypes.CEO, UserTypes.MANAGER]))
    ]
)
async def create_course(
    course_data: CourseCreateSchema, 
    session: SessionDependency
) -> CourseReadSchema | None:

    new_course = await CourseService.create(course_data, session)

    return new_course


@router.put(
    "/{course_id}", 
    response_model=CourseReadSchema,
    dependencies=[
        Depends(RoleChecker([UserTypes.CEO, UserTypes.MANAGER]))
    ]
)
async def update_course(
    course_id: Annotated[str, Depends(verify_course)], 
    course_data: CourseUpdateSchema, 
    session: SessionDependency
) -> CourseReadSchema | None:

    course_to_update = await CourseService.update(course_id, course_data, session)

    if course_to_update is None:
        raise ResourceNotFound("Course")

    return course_to_update


@router.delete(
    "/{course_id}", 
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[
        Depends(RoleChecker([UserTypes.CEO, UserTypes.MANAGER]))
    ]
)
async def delete_course(
    course_id: Annotated[str, Depends(UserTypes)], 
    session: SessionDependency
) -> None:

    course_to_delete = await CourseService.delete(course_id, session)

    if course_to_delete is None:
        raise ResourceNotFound("Course")

