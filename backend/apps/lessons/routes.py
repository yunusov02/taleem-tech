import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, status
from sqlmodel import func, select

from apps import clock
from apps.auth.permissions import Permission
from apps.auth.tenancy import EVERYBODY, Tenant, TenantDependency, can, owned
from apps.crud import PageParameters, paginate
from apps.lessons import holiday_service, service
from apps.lessons.models import Holiday, Lesson
from apps.lessons.schemas import (
    AttendanceInput,
    CancelInput,
    HolidayInput,
    HolidayRead,
    LessonDetail,
    LessonInput,
    LessonRead,
    LessonUpdate,
    MoveLessonInput,
    TopicInput,
)
from apps.marketing.tasks import get_guests
from apps.schemas import Page
from apps.types import LessonStatus

router = APIRouter()
holidays = APIRouter()

READ = can(Permission.GROUPS_READ)
MANAGE = can(Permission.GROUPS_MANAGE)
MARK = can(Permission.ATTENDANCE_MARK)
SETTINGS = can(Permission.SETTINGS_MANAGE)
OwnedLesson = Annotated[Lesson, owned(Lesson, "lesson_id")]
LessonWithDetails = Annotated[Lesson, owned(Lesson, "lesson_id", *service.WITH_DETAILS)]


async def _detail(tenant: Tenant, lesson_id: uuid.UUID) -> LessonDetail:
    lesson = await tenant.get(Lesson, lesson_id, *service.WITH_DETAILS, fresh=True)
    return await _with_people(tenant, lesson)


async def _with_people(tenant: Tenant, lesson: Lesson) -> LessonDetail:
    return LessonDetail.model_validate(
        {
            **{name: getattr(lesson, name) for name in LessonRead.model_fields},
            "roster": await service.get_roster(tenant, lesson),
            "guests": await get_guests(tenant, lesson),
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
    unmarked: bool = False,
):
    """Lessons in order of time. Both days are included.

    `unmarked=true`: only those that are over and still have to be marked.
    """
    statement = tenant.select(Lesson).options(*service.WITH_DETAILS)
    if group_id is not None:
        statement = statement.where(Lesson.group_id == group_id)
    if branch_id is not None:
        statement = statement.where(Lesson.group.has(branch_id=branch_id))
    if status is not None:
        statement = statement.where(Lesson.status == status)
    if unmarked:
        statement = statement.where(*service.is_unmarked())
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
async def get_lesson(lesson: LessonWithDetails, tenant: TenantDependency):
    """With everybody who should be there: the form for marking attendance."""
    return await _with_people(tenant, lesson)


@router.patch("/{lesson_id}", response_model=LessonDetail, dependencies=[MANAGE])
async def update_lesson(
    lesson: OwnedLesson, data: LessonUpdate, tenant: TenantDependency
):
    await service.update_lesson(tenant, lesson, data)
    return await _detail(tenant, lesson.id)


@router.put("/{lesson_id}/topic", response_model=LessonDetail, dependencies=[MARK])
async def set_topic(lesson: OwnedLesson, data: TopicInput, tenant: TenantDependency):
    """Teachers may do this much: the rest of a lesson is planned by the office."""
    await service.set_topic(tenant, lesson, data)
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


@router.post("/{lesson_id}/restore", response_model=LessonDetail, dependencies=[MANAGE])
async def restore_lesson(lesson: OwnedLesson, tenant: TenantDependency):
    """Undo a cancellation."""
    await service.restore_lesson(tenant, lesson)
    return await _detail(tenant, lesson.id)


@router.post("/{lesson_id}/move", response_model=LessonDetail, dependencies=[MANAGE])
async def move_lesson(
    lesson: OwnedLesson, data: MoveLessonInput, tenant: TenantDependency
):
    """Only this lesson. The weekly schedule is changed in /group-times."""
    await service.move_lesson(tenant, lesson, data)
    return await _detail(tenant, lesson.id)


@router.delete(
    "/{lesson_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[MANAGE]
)
async def delete_lesson(lesson: OwnedLesson, tenant: TenantDependency) -> None:
    await service.delete_lesson(tenant, lesson)


# --- holidays -------------------------------------------------------------


@holidays.get("", response_model=list[HolidayRead], dependencies=[EVERYBODY])
async def list_holidays(tenant: TenantDependency, year: int | None = None):
    statement = select(Holiday).order_by(Holiday.starts_on)
    if year is not None:
        statement = statement.where(func.extract("year", Holiday.starts_on) == year)
    return (await tenant.session.exec(statement)).all()


@holidays.post(
    "",
    response_model=HolidayRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[SETTINGS],
)
async def create_holiday(data: HolidayInput, tenant: TenantDependency):
    """Cancels the lessons of these days. The month still costs the same."""
    return await holiday_service.create_holiday(tenant, data)


@holidays.delete(
    "/{holiday_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[SETTINGS]
)
async def delete_holiday(
    holiday: Annotated[Holiday, owned(Holiday, "holiday_id")], tenant: TenantDependency
) -> None:
    """The lessons come back."""
    await holiday_service.delete_holiday(tenant, holiday)
