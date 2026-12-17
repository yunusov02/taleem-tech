"""Who and what is busy: one room, one teacher and one group have one lesson at a time."""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, time

from sqlalchemy import and_, or_
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.crud import one_at_a_time
from apps.errors import ApiError, ErrorCode
from apps.group.models import Group, GroupTeacher, GroupTime
from apps.group.schedule import WEEKDAYS, in_use
from apps.lessons.holidays import get_holidays
from apps.lessons.models import Lesson
from apps.lessons.planner import AHEAD
from apps.types import GroupStatus, LessonStatus, Weekday


@dataclass(frozen=True)
class Busy:
    """One lesson, or one time of the weekly schedule. Times are Tashkent times."""

    id: uuid.UUID
    group_id: uuid.UUID
    group_name: str
    room_id: uuid.UUID | None
    teacher_id: uuid.UUID | None
    start: time
    end: time


async def lock_schedule(session: AsyncSession) -> None:
    """One change of the schedule at a time in a centre, until the transaction ends.

    Otherwise two people could take the same room at once. Locks are always taken in
    this order: the schedule, groups (by id), lessons. Any other order can deadlock.
    """
    await one_at_a_time(session, "schedule")


async def get_teacher(session: AsyncSession, group_id: uuid.UUID) -> uuid.UUID | None:
    statement = select(GroupTeacher.membership_id).where(
        GroupTeacher.group_id == group_id, GroupTeacher.valid_to.is_(None)
    )
    return (await session.exec(statement)).first()


async def busy_weekly(session: AsyncSession, weekday: Weekday) -> list[Busy]:
    """The weekly schedule of all running groups on this weekday."""
    rows = await session.exec(
        select(GroupTime, Group.name, GroupTeacher.membership_id)
        .join(Group, Group.id == GroupTime.group_id)
        .outerjoin(
            GroupTeacher,
            and_(GroupTeacher.group_id == Group.id, GroupTeacher.valid_to.is_(None)),
        )
        .where(GroupTime.weekday == weekday, *in_use())
        .order_by(GroupTime.start_time)
    )
    return [
        Busy(t.id, t.group_id, name, t.room_id, teacher, t.start_time, t.end_time)
        for t, name, teacher in rows
    ]


def _as_busy(lesson: Lesson, group_name: str) -> Busy:
    return Busy(
        lesson.id,
        lesson.group_id,
        group_name,
        lesson.room_id,
        lesson.substitute_teacher_id or lesson.teacher_id,
        clock.local_time(lesson.starts_at),
        clock.local_time(lesson.ends_at),
    )


async def busy_on(session: AsyncSession, day: date) -> list[Busy]:
    """Lessons of one day, with those that are not in the calendar yet."""
    rows = await session.exec(
        select(Lesson, Group.name)
        .join(Group, Group.id == Lesson.group_id)
        .where(
            Lesson.starts_at >= clock.at(day),
            Lesson.starts_at < clock.at(day + clock.DAY),
            Lesson.status != LessonStatus.CANCELLED,
        )
        .order_by(Lesson.starts_at)
    )
    busy = [_as_busy(lesson, name) for lesson, name in rows]
    if day <= clock.today() + AHEAD or await get_holidays(session, day, day):
        return busy

    planned = await session.exec(
        select(Lesson.group_id, Lesson.scheduled_for).where(
            Lesson.scheduled_for >= clock.at(day),
            Lesson.scheduled_for < clock.at(day + clock.DAY),
        )
    )
    known = {(group_id, clock.local_time(at)) for group_id, at in planned}
    active = set(
        await session.exec(select(Group.id).where(Group.status == GroupStatus.ACTIVE))
    )
    weekly = await busy_weekly(session, WEEKDAYS[day.weekday()])
    return busy + [
        slot
        for slot in weekly
        if slot.group_id in active and (slot.group_id, slot.start) not in known
    ]


def free_gaps(
    busy: list[tuple[time, time]], opens: time, closes: time, minutes: int
) -> list[tuple[time, time]]:
    """What is left of the working day, if it is long enough."""

    def to_minutes(moment: time) -> int:
        return moment.hour * 60 + moment.minute

    gaps, free_from = [], opens
    for start, end in [*sorted(busy), (closes, closes)]:
        until = min(start, closes)
        if to_minutes(until) - to_minutes(free_from) >= minutes:
            gaps.append((free_from, until))
        free_from = max(free_from, end)
    return gaps


def _check(
    busy: Iterable[Busy],
    when: str,
    start: time,
    end: time,
    *,
    group_id: uuid.UUID,
    room_id: uuid.UUID | None,
    teacher_id: uuid.UUID | None,
) -> None:
    for other in busy:
        if other.start >= end or other.end <= start:
            continue
        if other.group_id == group_id:
            what = "group"
        elif room_id is not None and other.room_id == room_id:
            what = "room"
        elif teacher_id is not None and other.teacher_id == teacher_id:
            what = "teacher"
        else:
            continue
        raise ApiError(
            ErrorCode.TIME_TAKEN,
            what=what,
            when=when,
            start=f"{other.start:%H:%M}",
            end=f"{other.end:%H:%M}",
            group=other.group_name,
        )


async def _exceptions(session: AsyncSession) -> list[tuple[date, Busy]]:
    """Coming lessons that are not where the weekly schedule puts them."""
    rows = await session.exec(
        select(Lesson, Group.name)
        .join(Group, Group.id == Lesson.group_id)
        .where(
            Lesson.status == LessonStatus.PLANNED,
            Lesson.starts_at >= clock.at(clock.today()),
            or_(
                Lesson.scheduled_for.is_(None),
                Lesson.scheduled_for != Lesson.starts_at,
            ),
        )
    )
    return [(clock.local_date(row[0].starts_at), _as_busy(*row)) for row in rows]


async def check_weekly(
    session: AsyncSession, slot: GroupTime, teacher_id: uuid.UUID | None
) -> None:
    """A time in the weekly schedule. Call `lock_schedule` first."""
    wanted = {
        "group_id": slot.group_id,
        "room_id": slot.room_id,
        "teacher_id": teacher_id,
    }
    with session.no_autoflush:
        weekly = await busy_weekly(session, slot.weekday)
        exceptions = await _exceptions(session)
    others = [other for other in weekly if other.id != slot.id]
    _check(others, slot.weekday.value, slot.start_time, slot.end_time, **wanted)
    for day, other in exceptions:
        same_day = WEEKDAYS[day.weekday()] is slot.weekday
        if same_day and other.group_id != slot.group_id:
            _check([other], str(day), slot.start_time, slot.end_time, **wanted)


async def check_lesson(session: AsyncSession, lesson: Lesson) -> None:
    """One lesson that is new or has changed. Call `lock_schedule` first."""
    day = clock.local_date(lesson.starts_at)
    start = clock.local_time(lesson.starts_at)
    with session.no_autoflush:
        busy = await busy_on(session, day)
    # A group cannot have two lessons with the same beginning: the database checks
    # that. What is found here is the place of this very lesson in the schedule.
    others = [
        other
        for other in busy
        if other.id != lesson.id
        and (other.group_id, other.start) != (lesson.group_id, start)
    ]
    _check(
        others,
        str(day),
        start,
        clock.local_time(lesson.ends_at),
        group_id=lesson.group_id,
        room_id=lesson.room_id,
        teacher_id=lesson.substitute_teacher_id or lesson.teacher_id,
    )
