import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, status

from apps import clock
from apps.auth.permissions import Permission
from apps.auth.tenancy import Tenant, TenantDependency, can, owned
from apps.crud import PageParameters, paginate
from apps.lessons import service
from apps.lessons.models import Lesson
from apps.lessons.schemas import (
    AttendanceInput,
    CancelInput,
    LessonDetail,
    LessonInput,
    LessonRead,
    LessonUpdate,
)
from apps.schemas import Page
from apps.types import LessonStatus

router = APIRouter()

READ = can(Permission.GROUPS_READ)
MANAGE = can(Permission.GROUPS_MANAGE)
MARK = can(Permission.ATTENDANCE_MARK)
OwnedLesson = Annotated[Lesson, owned(Lesson, "lesson_id")]


async def _detail(tenant: Tenant, lesson_id: uuid.UUID) -> LessonDetail:
    lesson = await tenant.get(Lesson, lesson_id, *service.WITH_DETAILS, fresh=True)
    return LessonDetail.model_validate(
        {
            **{name: getattr(lesson, name) for name in LessonRead.model_fields},
            "roster": await service.get_roster(tenant, lesson),
        }
    )


@router.get("", response_model=Page[LessonRead], dependencies=[READ])
async def list_lessons(
    tenant: TenantDependency,
    page: PageParameters,
    group_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    status: LessonStatus | None = None,
    day_from: date | None = None,
    day_to: date | None = None,
):
    """Lessons in order of time. Both days are included."""
    statement = tenant.select(Lesson).options(*service.WITH_DETAILS)
    if group_id is not None:
        statement = statement.where(Lesson.group_id == group_id)
    if branch_id is not None:
        statement = statement.where(Lesson.group.has(branch_id=branch_id))
    if status is not None:
        statement = statement.where(Lesson.status == status)
    if day_from is not None:
        statement = statement.where(Lesson.starts_at >= clock.at(day_from))
    if day_to is not None:
        statement = statement.where(Lesson.starts_at < clock.at(day_to + clock.DAY))
    return await paginate(tenant.session, statement, page, Lesson.starts_at, Lesson.id)


@router.post(
    "",
    response_model=LessonDetail,
    status_code=status.HTTP_201_CREATED,
    dependencies=[MANAGE],
)
async def create_lesson(data: LessonInput, tenant: TenantDependency):
    lesson = await service.create_lesson(tenant, data)
    return await _detail(tenant, lesson.id)


@router.get("/{lesson_id}", response_model=LessonDetail, dependencies=[READ])
async def get_lesson(lesson: OwnedLesson, tenant: TenantDependency):
    """With everybody who should be there: the form for marking attendance."""
    return await _detail(tenant, lesson.id)


@router.patch("/{lesson_id}", response_model=LessonDetail, dependencies=[MANAGE])
async def update_lesson(
    lesson: OwnedLesson, data: LessonUpdate, tenant: TenantDependency
):
    await service.update_lesson(tenant, lesson, data)
    return await _detail(tenant, lesson.id)


@router.put("/{lesson_id}/attendance", response_model=LessonDetail, dependencies=[MARK])
async def mark_attendance(
    lesson: OwnedLesson, data: AttendanceInput, tenant: TenantDependency
):
    await service.mark_attendance(tenant, lesson, data)
    return await _detail(tenant, lesson.id)


@router.post("/{lesson_id}/cancel", response_model=LessonDetail, dependencies=[MANAGE])
async def cancel_lesson(
    lesson: OwnedLesson, data: CancelInput, tenant: TenantDependency
):
    await service.cancel_lesson(tenant, lesson, data.reason)
    return await _detail(tenant, lesson.id)


@router.delete(
    "/{lesson_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[MANAGE]
)
async def delete_lesson(lesson: OwnedLesson, tenant: TenantDependency) -> None:
    await service.delete_lesson(tenant, lesson)
