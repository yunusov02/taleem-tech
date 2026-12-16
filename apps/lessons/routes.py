from fastapi import APIRouter, status

from apps.auth.dependencies import OFFICE, OFFICE_AND_TEACHERS
from apps.auth.tenancy import OwnedLesson, TenantDependency
from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.group.groups.models import Group
from apps.users.models import Users

from .models import Lessons
from .schemas import (
    LessonCreateSchema,
    LessonDetailSchema,
    LessonReadSchema,
    LessonUpdateSchema,
)
from .service import LessonsService

lessonrouter = APIRouter()


@lessonrouter.get(
    "/", response_model=list[LessonReadSchema], dependencies=[OFFICE_AND_TEACHERS]
)
async def get_all_lessons(
    session: SessionDependency,
    commons: CommonParametersDependency,
    tenant: TenantDependency,
):
    return await LessonsService.get_all(session, commons, tenant.owns(Lessons))


@lessonrouter.get(
    "/{lesson_id}",
    response_model=LessonDetailSchema,
    dependencies=[OFFICE_AND_TEACHERS],
)
async def get_lesson_by_id(lesson: OwnedLesson):
    return lesson


@lessonrouter.post(
    "/",
    response_model=LessonReadSchema,
    status_code=status.HTTP_201_CREATED,
    dependencies=[OFFICE],
)
async def create_lesson(
    lesson_data: LessonCreateSchema,
    session: SessionDependency,
    tenant: TenantDependency,
):
    await tenant.check((Group, lesson_data.group_id), (Users, lesson_data.teacher_id))
    lesson_data.author_id = tenant.user.id
    return await LessonsService.create(lesson_data, session)


@lessonrouter.put(
    "/{lesson_id}", response_model=LessonReadSchema, dependencies=[OFFICE]
)
async def update_lesson(
    lesson: OwnedLesson,
    lesson_data: LessonUpdateSchema,
    session: SessionDependency,
    tenant: TenantDependency,
):
    await tenant.check((Group, lesson_data.group_id), (Users, lesson_data.teacher_id))
    lesson_data.author_id = lesson.author_id
    return await LessonsService.update(lesson.id, lesson_data, session)


@lessonrouter.delete(
    "/{lesson_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[OFFICE]
)
async def delete_lesson(lesson: OwnedLesson, session: SessionDependency) -> None:
    await LessonsService.delete(lesson.id, session)
