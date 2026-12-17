import uuid
from datetime import date
from typing import Any

from sqlalchemy.orm import joinedload, selectinload
from sqlmodel import func, select, update

from apps import clock
from apps.auth.models import Membership
from apps.auth.tenancy import Tenant
from apps.branch.models import Branch
from apps.course.models import Course
from apps.crud import apply, save
from apps.enrollment.models import Enrollment
from apps.errors import ApiError, ErrorCode
from apps.group.conflicts import check_weekly, get_teacher, lock_schedule
from apps.group.models import Group, GroupTeacher, GroupTime, WaitlistEntry
from apps.group.schedule import RUNNING, in_use
from apps.group.schemas import (
    CloseInput,
    GroupInput,
    GroupTimeInput,
    GroupTimeUpdate,
    GroupUpdate,
)
from apps.lessons.models import Lesson
from apps.lessons.planner import change_upcoming, drop_lessons, plan_group
from apps.payments.billing import lock_group, settle
from apps.payments.models import LedgerEntry
from apps.room.models import Room
from apps.types import (
    EnrollmentStatus,
    GroupStatus,
    LeftReason,
    LessonStatus,
    PriceType,
    WaitlistStatus,
)

# Everything GroupRead shows, in the same query.
WITH_DETAILS = (
    joinedload(Group.branch),
    joinedload(Group.course),
    joinedload(Group.current_teacher)
    .joinedload(GroupTeacher.membership)
    .joinedload(Membership.user),
)
WITH_TIMES = selectinload(Group.times).joinedload(GroupTime.room)

TAKES_PLACE = (EnrollmentStatus.ACTIVE, EnrollmentStatus.FROZEN)


def _places_taken(group_id: uuid.UUID) -> Any:
    """A frozen student keeps their place."""
    return select(func.count(Enrollment.id)).where(
        Enrollment.group_id == group_id,
        Enrollment.status.in_(TAKES_PLACE),
        Enrollment.deleted_at.is_(None),
    )


async def count_students(tenant: Tenant, group_id: uuid.UUID) -> int:
    return (await tenant.session.exec(_places_taken(group_id))).one()


async def count_people(tenant: Tenant, group_id: uuid.UUID) -> tuple[int, int]:
    """Students, and those who wait for a place."""
    waiting = select(func.count(WaitlistEntry.id)).where(
        WaitlistEntry.group_id == group_id,
        WaitlistEntry.status == WaitlistStatus.WAITING,
        WaitlistEntry.deleted_at.is_(None),
    )
    statement = select(
        _places_taken(group_id).scalar_subquery(), waiting.scalar_subquery()
    )
    return (await tenant.session.exec(statement)).one()


async def _has_started(tenant: Tenant, group_id: uuid.UUID) -> bool:
    """Until the first lesson is held, everything about the group may be changed."""
    statement = select(Lesson.id).where(
        Lesson.group_id == group_id, Lesson.status == LessonStatus.HELD
    )
    return (await tenant.session.exec(statement.limit(1))).first() is not None


async def _replan(tenant: Tenant, group: Group) -> None:
    """The calendar, and the price of a lesson this month, follow the schedule."""
    await lock_group(tenant.session, group.id)
    await plan_group(tenant.session, group)
    if group.price_type is PriceType.MONTHLY:
        await settle(tenant.session, group, clock.today(), created_by_id=tenant.id)


async def _get_room(
    tenant: Tenant, group: Group, room_id: uuid.UUID | None
) -> Room | None:
    if room_id is None:
        return None
    room = await tenant.get(Room, room_id)
    if room.branch_id != group.branch_id:
        raise ApiError(ErrorCode.ROOM_IN_ANOTHER_BRANCH)
    return room


def _check_dates(group: Group) -> None:
    if group.started_on and group.ends_on and group.ends_on < group.started_on:
        raise ApiError(ErrorCode.WRONG_DATES)


async def create_group(
    tenant: Tenant, data: GroupInput, *, commit: bool = True
) -> Group:
    course = await tenant.get(Course, data.course_id)
    await tenant.check((Branch, data.branch_id), (Membership, data.teacher_id))

    group = Group(
        **data.model_dump(exclude={"teacher_id", "times"}), created_by_id=tenant.id
    )
    if group.price is None:
        group.price = course.price
    if group.price_type is None:
        group.price_type = course.price_type
    if group.lessons_total is None:
        group.lessons_total = course.lessons_count
    _check_dates(group)
    await save(tenant.session, group, commit=False)

    await lock_schedule(tenant.session)
    if data.teacher_id is not None:
        since = min(group.started_on or clock.today(), clock.today())
        tenant.session.add(
            GroupTeacher(
                group_id=group.id, membership_id=data.teacher_id, valid_from=since
            )
        )
    for time in data.times:
        await _add_time(tenant, group, time, data.teacher_id)
    await _replan(tenant, group)
    await save(tenant.session, commit=commit)
    return group


async def update_group(tenant: Tenant, group: Group, data: GroupUpdate) -> Group:
    await tenant.check((Course, data.course_id))
    await lock_schedule(tenant.session)  # before the group itself, like everywhere
    old_price_type, was_running = group.price_type, group.status in RUNNING
    apply(group, data)
    if data.status is not None and not was_running and data.ends_on is None:
        group.ends_on = None  # opened again: the day it was closed is no longer true
    _check_dates(group)

    if group.price_type is not old_price_type:
        charged = select(LedgerEntry.id).where(LedgerEntry.group_id == group.id)
        if (await tenant.session.exec(charged.limit(1))).first():
            raise ApiError(ErrorCode.GROUP_CHARGED)
    await save(tenant.session, group, commit=False)
    if group.status in RUNNING and not was_running:
        # Meanwhile somebody else may have taken the room or the teacher.
        teacher_id = await get_teacher(tenant.session, group.id)
        for time in await _current_times(tenant, group.id):
            await check_weekly(tenant.session, time, teacher_id)
    await _replan(tenant, group)
    await save(tenant.session)
    return group


async def delete_group(tenant: Tenant, group: Group) -> None:
    """Only a group that was made by mistake. Others are completed or cancelled."""
    if await count_students(tenant, group.id) or await _has_started(tenant, group.id):
        raise ApiError(ErrorCode.GROUP_NOT_EMPTY)
    group.deleted_at = clock.now()
    await drop_lessons(tenant.session, group.id, clock.today())
    await save(tenant.session, group)


async def close_group(tenant: Tenant, group_id: uuid.UUID, data: CloseInput) -> None:
    """The students leave, the room and the teacher are free, the calendar is empty.

    Lessons up to the last day stay, also those that nobody has marked yet.
    """
    session = tenant.session
    last_day = data.last_day or clock.today()
    if last_day > clock.today():
        raise ApiError(ErrorCode.IN_THE_FUTURE)
    group = await lock_group(session, group_id)
    if group.status not in RUNNING:
        raise ApiError(ErrorCode.GROUP_CLOSED)

    held_later = select(Lesson.id).where(
        Lesson.group_id == group.id,
        Lesson.status == LessonStatus.HELD,
        Lesson.starts_at >= clock.at(last_day + clock.DAY),
    )
    if (await session.exec(held_later.limit(1))).first():
        raise ApiError(ErrorCode.MARKED_LATER)

    current = select(Enrollment).where(
        Enrollment.group_id == group.id, Enrollment.status.in_(TAKES_PLACE)
    )
    completed = data.status is GroupStatus.COMPLETED
    for enrollment in (await session.exec(current)).all():
        # Somebody who was to come later has been here for no day at all.
        enrollment.left_on = max(last_day, enrollment.joined_on)
        if completed:
            enrollment.status = EnrollmentStatus.COMPLETED
        else:
            enrollment.status = EnrollmentStatus.LEFT
            enrollment.left_reason = LeftReason.GROUP_CLOSED

    group.status, group.ends_on = data.status, last_day
    _check_dates(group)
    await drop_lessons(session, group.id, last_day + clock.DAY)
    if group.price_type is PriceType.MONTHLY:
        # An extra lesson that will not be held no longer shares the price.
        months = {clock.month_of(day): day for day in (last_day, clock.today())}
        for day in months.values():
            await settle(session, group, day, created_by_id=tenant.id)
    await save(session, group)


async def _current_times(tenant: Tenant, group_id: uuid.UUID) -> list[GroupTime]:
    statement = select(GroupTime).where(GroupTime.group_id == group_id, *in_use())
    return (await tenant.session.exec(statement)).all()


async def set_teacher(
    tenant: Tenant, group_id: uuid.UUID, teacher_id: uuid.UUID, since: date | None
) -> None:
    """Lessons that have already been held keep the teacher who held them."""
    since = since or clock.today()
    if since > clock.today():
        raise ApiError(ErrorCode.IN_THE_FUTURE)
    await tenant.check((Membership, teacher_id))
    await lock_schedule(tenant.session)
    group = await lock_group(tenant.session, group_id)
    for time in await _current_times(tenant, group.id):
        await check_weekly(tenant.session, time, teacher_id)

    statement = select(GroupTeacher).where(
        GroupTeacher.group_id == group.id, GroupTeacher.valid_to.is_(None)
    )
    current = (await tenant.session.exec(statement)).first()
    if current is not None:
        if current.membership_id == teacher_id:
            return
        if since < current.valid_from:
            raise ApiError(ErrorCode.BEFORE_CURRENT_TEACHER)
        if since == current.valid_from:
            await tenant.session.delete(current)
        else:
            current.valid_to = since - clock.DAY
        # The index allows one open row, so the old one has to be closed first.
        await tenant.session.flush()

    tenant.session.add(
        GroupTeacher(group_id=group.id, membership_id=teacher_id, valid_from=since)
    )
    await tenant.session.exec(
        update(Lesson)
        .where(
            Lesson.group_id == group.id,
            Lesson.status == LessonStatus.PLANNED,
            Lesson.starts_at >= clock.at(since),
        )
        .values(teacher_id=teacher_id)
    )
    await save(tenant.session)


# --- schedule -------------------------------------------------------------


async def add_time(tenant: Tenant, group: Group, data: GroupTimeInput) -> GroupTime:
    await lock_schedule(tenant.session)
    teacher_id = await get_teacher(tenant.session, group.id)
    time = await _add_time(tenant, group, data, teacher_id)
    await _replan(tenant, group)
    await save(tenant.session)
    return time


async def _add_time(
    tenant: Tenant, group: Group, data: GroupTimeInput, teacher_id: uuid.UUID | None
) -> GroupTime:
    time = GroupTime(group_id=group.id, **data.model_dump())
    time.room = await _get_room(tenant, group, data.room_id)
    # A lesson that is added later must not change the months before it.
    if await _has_started(tenant, group.id):
        time.valid_from = clock.today()
    await check_weekly(tenant.session, time, teacher_id)
    await save(tenant.session, time, commit=False)
    return time


async def change_time(
    tenant: Tenant, time: GroupTime, data: GroupTimeUpdate
) -> GroupTime:
    group = await tenant.get(Group, time.group_id)
    await lock_schedule(tenant.session)
    teacher_id = await get_teacher(tenant.session, group.id)
    old_room_id = time.room_id
    values: dict[str, Any] = data.model_dump(exclude_unset=True)
    new = GroupTimeInput(
        **{
            key: values.get(key, getattr(time, key))
            for key in GroupTimeInput.model_fields
        }
    )
    moved = any(
        getattr(new, key) != getattr(time, key)
        for key in ("weekday", "start_time", "end_time")
    )
    if moved and await _close_past(tenant, time):
        changed = GroupTime(
            group_id=group.id, **new.model_dump(), valid_from=clock.today()
        )
    else:
        changed = time
        for key, value in new.model_dump().items():
            setattr(changed, key, value)
    changed.room = await _get_room(tenant, group, new.room_id)

    await check_weekly(tenant.session, changed, teacher_id)
    await save(tenant.session, changed, commit=False)
    await _replan(tenant, group)
    await change_upcoming(tenant.session, changed, old_room_id)
    await save(tenant.session)
    return changed


async def remove_time(tenant: Tenant, time: GroupTime) -> None:
    group = await tenant.get(Group, time.group_id)
    await lock_schedule(tenant.session)
    if not await _close_past(tenant, time):
        time.deleted_at = clock.now()
    await save(tenant.session, time, commit=False)
    await _replan(tenant, group)
    await save(tenant.session)


async def _close_past(tenant: Tenant, time: GroupTime) -> bool:
    """End a time that was used before today. False: it never was, change it freely."""
    today = clock.today()
    used = time.valid_from is None or time.valid_from < today
    if not used or not await _has_started(tenant, time.group_id):
        return False
    time.valid_to = today - clock.DAY
    await tenant.session.flush()
    return True
