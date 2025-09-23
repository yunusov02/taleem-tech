from typing import Annotated
from fastapi import APIRouter, Form, HTTPException, status

from apps.dependencies import SessionDependency, CommonParametersDependency

from .models import Course
from .service import CourseService
from .schemas import (
    CourseCreateSchema,
    CourseReadSchema,
    CourseUpdateSchema
)

router= APIRouter()


@router.get("/", response_model=list[CourseReadSchema])
async def get_all_courses(
    session: SessionDependency, 
    commons: CommonParametersDependency
) -> list[CourseReadSchema] | None:
    courses = await CourseService.get_all_courses(session, commons)
    return courses


@router.get('/{course_id}', response_model=CourseReadSchema)
async def get_course_by_id(
    course_id: str, 
    session: SessionDependency
) -> CourseReadSchema | dict:
    
    course = await CourseService.get_course_by_id(course_id, session)
    
    if course is None:
        HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="The Course not found"
        )

    return course


@router.get("/parent/{parent_id}", response_model=list[CourseReadSchema])
async def get_parent_courses(
    parent_id: str, 
    session: SessionDependency, 
    commons: CommonParametersDependency
) -> list[CourseReadSchema] | None:

    courses = await CourseService.get_courses_by_parent(parent_id, session, commons)
    return courses


@router.post(
    '/', 
    response_model=CourseReadSchema, 
    status_code=status.HTTP_201_CREATED
)
async def create_course(
    course_data: CourseCreateSchema, 
    session: SessionDependency
) -> CourseReadSchema | None:
    new_course = await CourseService.create_course(course_data, session)

    return new_course


@router.put('/{course_id}', response_model=CourseReadSchema)
async def update_course(
    course_id: str, 
    course_data: CourseUpdateSchema, 
    session: SessionDependency
) -> CourseReadSchema | None:

    course_to_update = await CourseService.update_course(course_id, course_data, session)

    if course_to_update is None:
        HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="The Course not found"
        )

    return course_to_update


@router.delete('/{course_id}', status_code=status.HTTP_204_NO_CONTENT)
async def delete_course(course_id: str, session: SessionDependency) -> None:

    course_to_delete = await CourseService.delete_course(course_id, session)

    if course_to_delete is None:
        HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="The Course not found"
        )


