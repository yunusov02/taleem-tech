import uuid
from datetime import date, time
from typing import Annotated

from fastapi import APIRouter, Query, status
from sqlalchemy.orm import joinedload, selectinload
from sqlmodel import func, select

from apps import clock
from apps.auth.models import Membership
from apps.auth.permissions import Permission
from apps.auth.tenancy import TenantDependency, can, owned
from apps.branch.models import Branch
from apps.crud import PageParameters, apply, matches, paginate, save, soft_delete
from apps.enrollment.models import Enrollment
from apps.errors import ApiError, ErrorCode
from apps.group import service, waitlist
from apps.group.conflicts import busy_on, busy_weekly, free_gaps
from apps.group.models import Group, GroupTeacher, GroupTime, WaitlistEntry
from apps.group.schedule import in_use
from apps.group.schemas import (
    CloseInput,
    FreePlace,
    GroupDetail,
    GroupInput,
    GroupRead,
    GroupTeacherRead,
    GroupTimeInput,
    GroupTimeRead,
    GroupTimeUpdate,
    GroupUpdate,
    Journal,
    TeacherInput,
    TimetableRow,
    WaitlistInput,
    WaitlistRead,
    WaitlistUpdate,
)
from apps.lessons.models import Lesson
from apps.lessons.schemas import LessonRead
from apps.lessons.service import WITH_DETAILS as LESSON_DETAILS
from apps.room.models import Room
from apps.schemas import Page
from apps.student.models import Student
from apps.types import GroupStatus, WaitlistStatus, Weekday

groups = APIRouter()
group_times = APIRouter()
timetable = APIRouter()
waitlist_entries = APIRouter()

READ = can(Permission.GROUPS_READ)
MANAGE = can(Permission.GROUPS_MANAGE)

OwnedGroup = Annotated[Group, owned(Group, "group_id")]
OwnedEntry = Annotated[WaitlistEntry, owned(WaitlistEntry, "waitlist_entry_id")]
OwnedTime = Annotated[
    GroupTime, owned(GroupTime, "group_time_id", joinedload(GroupTime.room))
]


async def _detail(tenant: TenantDependency, group_id: uuid.UUID) -> GroupDetail:
    options = (*service.WITH_DETAILS, service.WITH_TIMES)
    group = await tenant.get(Group, group_id, *options, fresh=True)
    detail = GroupDetail.model_validate(group)
    detail.students_count, detail.waiting_count = await service.count_people(
        tenant, group.id
    )
    return detail


@groups.get("", response_model=Page[GroupRead], dependencies=[READ])
async def list_groups(
    tenant: TenantDependency,
    page: PageParameters,
    branch_id: uuid.UUID | None = None,
    course_id: uuid.UUID | None = None,
    teacher_id: uuid.UUID | None = None,
    status: GroupStatus | None = None,
    weekday: Weekday | None = None,
):
    statement = (
        tenant.select(Group)
        .where(*matches(page.q, Group.name))
        .options(*service.WITH_DETAILS)
    )
    if branch_id is not None:
        statement = statement.where(Group.branch_id == branch_id)
    if course_id is not None:
        statement = statement.where(Group.course_id == course_id)
    if teacher_id is not None:
        current = select(GroupTeacher.group_id).where(
            GroupTeacher.membership_id == teacher_id, GroupTeacher.valid_to.is_(None)
        )
        statement = statement.where(Group.id.in_(current))
    if status is not None:
        statement = statement.where(Group.status == status)
    if weekday is not None:
        times = select(GroupTime.group_id).where(
            GroupTime.weekday == weekday, *in_use()
        )
        statement = statement.where(Group.id.in_(times))
    return await paginate(
        tenant.session, statement, page, Group.created_at.desc(), Group.id
    )


@groups.post(
    "",
    response_model=GroupDetail,
    status_code=status.HTTP_201_CREATED,
    dependencies=[MANAGE],
)
async def create_group(data: GroupInput, tenant: TenantDependency):
    group = await service.create_group(tenant, data)
    return await _detail(tenant, group.id)


@groups.get("/{group_id}", response_model=GroupDetail, dependencies=[READ])
async def get_group(group: OwnedGroup, tenant: TenantDependency):
    return await _detail(tenant, group.id)


@groups.post("/{group_id}/close", response_model=GroupDetail, dependencies=[MANAGE])
async def close_group(group: OwnedGroup, data: CloseInput, tenant: TenantDependency):
    """To open it again, change its status to `active`. The students are added anew."""
    await service.close_group(tenant, group.id, data)
    return await _detail(tenant, group.id)


@groups.patch("/{group_id}", response_model=GroupDetail, dependencies=[MANAGE])
async def update_group(group: OwnedGroup, data: GroupUpdate, tenant: TenantDependency):
    """A new price applies to lessons that are marked from now on."""
    await service.update_group(tenant, group, data)
    return await _detail(tenant, group.id)


@groups.delete(
    "/{group_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[MANAGE]
)
async def delete_group(group: OwnedGroup, tenant: TenantDependency) -> None:
    await service.delete_group(tenant, group)


@groups.get(
    "/{group_id}/teachers", response_model=list[GroupTeacherRead], dependencies=[READ]
)
async def list_teachers(group: OwnedGroup, tenant: TenantDependency):
    """Everybody who has taught the group, the current teacher first."""
    statement = (
        select(GroupTeacher)
        .where(GroupTeacher.group_id == group.id)
        .options(joinedload(GroupTeacher.membership).joinedload(Membership.user))
        .order_by(GroupTeacher.valid_from.desc())
    )
    return (await tenant.session.exec(statement)).all()


@groups.put("/{group_id}/teacher", response_model=GroupDetail, dependencies=[MANAGE])
async def set_teacher(group: OwnedGroup, data: TeacherInput, tenant: TenantDependency):
    await service.set_teacher(tenant, group.id, data.teacher_id, data.since)
    return await _detail(tenant, group.id)


@groups.get("/{group_id}/journal", response_model=Journal, dependencies=[READ])
async def get_journal(
    group: OwnedGroup, tenant: TenantDependency, month: date | None = None
):
    """Lessons of one month (any day of it) and who came to them."""
    first = clock.month_of(month or clock.today())
    last = clock.next_month(first)
    lessons = await tenant.session.exec(
        select(Lesson)
        .where(
            Lesson.group_id == group.id,
            Lesson.starts_at >= clock.at(first),
            Lesson.starts_at < clock.at(last),
        )
        .options(selectinload(Lesson.attendance))
        .order_by(Lesson.starts_at)
    )
    present = select(Enrollment.student_id).where(
        Enrollment.group_id == group.id,
        Enrollment.deleted_at.is_(None),
        Enrollment.joined_on < last,
        (Enrollment.left_on.is_(None)) | (Enrollment.left_on >= first),
    )
    students = await tenant.session.exec(
        select(Student)
        .where(Student.id.in_(present))
        .order_by(Student.last_name, Student.first_name)
        .execution_options(include_deleted=True)
    )
    return {"students": students.all(), "lessons": lessons.all()}


# --- schedule -------------------------------------------------------------


@groups.post(
    "/{group_id}/times",
    response_model=GroupTimeRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[MANAGE],
)
async def add_group_time(
    group: OwnedGroup, data: GroupTimeInput, tenant: TenantDependency
):
    return await service.add_time(tenant, group, data)


@group_times.patch(
    "/{group_time_id}", response_model=GroupTimeRead, dependencies=[MANAGE]
)
async def change_group_time(
    time: OwnedTime, data: GroupTimeUpdate, tenant: TenantDependency
):
    """If the group already has lessons, the old time ends yesterday.

    The answer is then a new row with a new id.
    """
    return await service.change_time(tenant, time, data)


@group_times.delete(
    "/{group_time_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[MANAGE]
)
async def remove_group_time(time: OwnedTime, tenant: TenantDependency) -> None:
    await service.remove_time(tenant, time)


@timetable.get("", response_model=list[TimetableRow], dependencies=[READ])
async def get_timetable(
    tenant: TenantDependency,
    branch_id: uuid.UUID | None = None,
    weekday: Weekday | None = None,
):
    """The weekly schedule of all running groups."""
    group = joinedload(GroupTime.group)
    statement = (
        tenant.select(GroupTime)
        .where(*in_use())
        .options(
            joinedload(GroupTime.room),
            group.joinedload(Group.current_teacher)
            .joinedload(GroupTeacher.membership)
            .joinedload(Membership.user),
        )
        .order_by(GroupTime.start_time, GroupTime.id)
    )
    if branch_id is not None:
        groups_there = select(Group.id).where(Group.branch_id == branch_id)
        statement = statement.where(GroupTime.group_id.in_(groups_there))
    if weekday is not None:
        statement = statement.where(GroupTime.weekday == weekday)
    rows = (await tenant.session.exec(statement)).all()
    return [
        {
            **row.model_dump(include={"id", "weekday", "start_time", "end_time"}),
            "group": row.group,
            "teacher": row.group.teacher,
            "room": row.room,
        }
        for row in rows
    ]


CalendarDays = Query(description="At most 42 days: a month with its edges")


@timetable.get("/calendar", response_model=list[LessonRead], dependencies=[READ])
async def get_calendar(
    tenant: TenantDependency,
    day_from: date,
    day_to: Annotated[date, CalendarDays],
    branch_id: uuid.UUID | None = None,
    group_id: uuid.UUID | None = None,
    room_id: uuid.UUID | None = None,
    teacher_id: uuid.UUID | None = None,
):
    """Every lesson between two days, for the views by day, week and month."""
    if not 0 <= (day_to - day_from).days < 42:
        raise ApiError(ErrorCode.WRONG_DATES)
    statement = (
        tenant.select(Lesson)
        .where(
            Lesson.starts_at >= clock.at(day_from),
            Lesson.starts_at < clock.at(day_to + clock.DAY),
        )
        .options(*LESSON_DETAILS)
        .order_by(Lesson.starts_at, Lesson.id)
    )
    if branch_id is not None:
        groups_there = select(Group.id).where(Group.branch_id == branch_id)
        statement = statement.where(Lesson.group_id.in_(groups_there))
    if group_id is not None:
        statement = statement.where(Lesson.group_id == group_id)
    if room_id is not None:
        statement = statement.where(Lesson.room_id == room_id)
    if teacher_id is not None:
        # The substitute, if there is one.
        teacher = func.coalesce(Lesson.substitute_teacher_id, Lesson.teacher_id)
        statement = statement.where(teacher == teacher_id)
    return (await tenant.session.exec(statement)).all()


@timetable.get("/free", response_model=list[FreePlace], dependencies=[READ])
async def find_free_places(
    tenant: TenantDependency,
    branch_id: uuid.UUID,
    minutes: Annotated[int, Query(ge=15, le=600)],
    weekday: Weekday | None = None,
    day: date | None = None,
    teacher_id: uuid.UUID | None = None,
    group_id: uuid.UUID | None = None,
    opens_at: time = time(8),
    closes_at: time = time(21),
):
    """When is there a free room, and also the teacher and the group are free?

    `weekday` searches the weekly schedule (for a group), `day` one day (to move a
    lesson).
    """
    if (weekday is None) == (day is None):
        raise ApiError(ErrorCode.DAY_OR_WEEKDAY)
    await tenant.check((Branch, branch_id))
    if day is not None:
        busy = await busy_on(tenant.session, day)
    else:
        busy = await busy_weekly(tenant.session, weekday)
    rooms = await tenant.session.exec(
        select(Room).where(Room.branch_id == branch_id).order_by(Room.name)
    )
    return [
        {"room": room, "start_time": start, "end_time": end}
        for room in rooms.all()
        for start, end in free_gaps(
            [
                (other.start, other.end)
                for other in busy
                if other.room_id == room.id
                or (teacher_id is not None and other.teacher_id == teacher_id)
                or other.group_id == group_id
            ],
            opens_at,
            closes_at,
            minutes,
        )
    ]


# --- waitlist -------------------------------------------------------------


async def _entry(tenant: TenantDependency, entry_id: uuid.UUID) -> WaitlistEntry:
    return await tenant.get(WaitlistEntry, entry_id, *waitlist.WITH_DETAILS, fresh=True)


@waitlist_entries.get("", response_model=Page[WaitlistRead], dependencies=[MANAGE])
async def list_waiting(
    tenant: TenantDependency,
    page: PageParameters,
    group_id: uuid.UUID | None = None,
    course_id: uuid.UUID | None = None,
    student_id: uuid.UUID | None = None,
    status: WaitlistStatus | None = WaitlistStatus.WAITING,
):
    """First come, first served. `course_id` also finds those who wait for its groups."""
    statement = tenant.select(WaitlistEntry).options(*waitlist.WITH_DETAILS)
    if page.q:
        name = Student.first_name + " " + Student.last_name
        found = select(Student.id).where(*matches(page.q, name, Student.phone_number))
        statement = statement.where(WaitlistEntry.student_id.in_(found))
    if group_id is not None:
        statement = statement.where(WaitlistEntry.group_id == group_id)
    if course_id is not None:
        statement = statement.where(waitlist.interested_in(course_id))
    if student_id is not None:
        statement = statement.where(WaitlistEntry.student_id == student_id)
    if status is not None:
        statement = statement.where(WaitlistEntry.status == status)
    return await paginate(
        tenant.session, statement, page, WaitlistEntry.created_at, WaitlistEntry.id
    )


@waitlist_entries.post(
    "",
    response_model=WaitlistRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[MANAGE],
)
async def add_waiting(data: WaitlistInput, tenant: TenantDependency):
    entry = await waitlist.add(tenant, data)
    return await _entry(tenant, entry.id)


@waitlist_entries.patch(
    "/{waitlist_entry_id}", response_model=WaitlistRead, dependencies=[MANAGE]
)
async def update_waiting(
    entry: OwnedEntry, data: WaitlistUpdate, tenant: TenantDependency
):
    """They are taken off the list by `POST /enrollments`, not here."""
    apply(entry, data)
    await save(tenant.session, entry)
    return await _entry(tenant, entry.id)


@waitlist_entries.delete(
    "/{waitlist_entry_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[MANAGE],
)
async def delete_waiting(entry: OwnedEntry, tenant: TenantDependency) -> None:
    await soft_delete(tenant.session, entry)
