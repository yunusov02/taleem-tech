from fastapi import APIRouter, HTTPException, status

from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.errors import ResourceNotFound

from .service import LessonsService, AttendanceService

from .models import LessonStudents, Lessons

from .schemas import (
    LessonCreateSchema,
    LessonUpdateSchema,
    LessonReadSchema,

    LessonStudentsCreateSchema,
    LessonStudentsReadSchema,
    LessonStudentsUpdateSchema
)


lessonrouter = APIRouter()


@lessonrouter.get("/", response_model=list[LessonReadSchema])
async def get_all_lessons(
    session: SessionDependency, commons: CommonParametersDependency
) -> list[LessonReadSchema] | None:
    lessons = await LessonsService.get_all(session, commons)
    return lessons


@lessonrouter.get("/{lesson_id}", response_model=LessonReadSchema)
async def get_lesson_by_id(
    lesson_id: str, session: SessionDependency
) -> LessonReadSchema | None:
    lesson = await LessonsService.get_by_id(lesson_id, session)

    if lesson is None:
        raise ResourceNotFound("Lesson")

    return lesson


@lessonrouter.post(
    "/", response_model=LessonReadSchema, status_code=status.HTTP_201_CREATED
)
async def create_lesson(
    lesson_data: LessonCreateSchema, session: SessionDependency
) -> LessonReadSchema | None:
    lesson_to_create = await LessonsService.create(lesson_data, session)

    return lesson_to_create


@lessonrouter.put(
    "/{lesson_id}", response_model=LessonReadSchema, status_code=status.HTTP_200_OK
)
async def update_lesson(
    lesson_id: str, lesson_data: LessonUpdateSchema, session: SessionDependency
) -> LessonReadSchema | None:
    lesson_to_update = await LessonsService.update(lesson_id, lesson_data, session)

    if lesson_to_update is None:
        raise ResourceNotFound("Lesson")

    return lesson_to_update


@lessonrouter.delete("/{lesson_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_lesson(lesson_id: str, session: SessionDependency):

    lesson_to_delete = await LessonsService.delete(lesson_id, session)

    if lesson_to_delete is None:
        raise ResourceNotFound("Lesson")
