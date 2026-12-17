"""Creates lessons from the weekly schedule.

Runs every night for all centres (apps/worker.py), and at once when the schedule of
a group changes. Running it twice changes nothing: the database allows only one
lesson per place in the schedule.
"""

import uuid
from datetime import date, datetime, timedelta

from sqlalchemy import ColumnElement, or_
from sqlalchemy.dialects.postgresql import insert
from sqlmodel import select, update
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.group.models import Group, GroupTeacher, GroupTime
from apps.group.schedule import Slot, slots
from apps.lessons.holidays import get_holidays
from apps.lessons.models import Lesson
from apps.types import GroupStatus, LessonStatus, PriceType

AHEAD = timedelta(days=35)  # the calendar can show the whole next month
# If the job did not run for some days, their lessons still appear.
CATCH_UP = timedelta(days=7)


async def _wanted(session: AsyncSession, group: Group) -> dict[datetime, Slot]:
    """What should be in the calendar, by the beginning of the lesson."""
    if group.status is GroupStatus.FORMING or group.deleted_at is not None:
        return {}
    today = clock.today()
    first = max(
        today - CATCH_UP,
        clock.local_date(group.created_at),
        group.started_on or date.min,
    )
    last = min(today + AHEAD, group.ends_on or date.max)
    if group.status is not GroupStatus.ACTIVE:
        last = min(last, today)  # closed today: today's lesson may have been held
    if last < first:
        return {}
    times = await session.exec(select(GroupTime).where(GroupTime.group_id == group.id))
    free = await get_holidays(session, first, last)
    wanted = [
        slot
        for slot in slots(times, first, last)
        if clock.local_date(slot.starts_at) not in free
    ]
    if group.price_type is PriceType.COURSE and group.lessons_total:
        wanted = await _within_course(session, group, wanted, first)
    return {slot.starts_at: slot for slot in wanted}


async def _within_course(
    session: AsyncSession, group: Group, wanted: list[Slot], first: date
) -> list[Slot]:
    """A paid course has an agreed number of lessons and then it is over."""
    lessons = await session.exec(
        select(Lesson.scheduled_for, Lesson.starts_at, Lesson.status).where(
            Lesson.group_id == group.id,
            Lesson.deleted_at.is_(None),
            Lesson.is_bonus.is_(False),
        )
    )
    cancelled, left = set(), group.lessons_total
    for scheduled_for, starts_at, status in lessons:
        if status is LessonStatus.CANCELLED:
            cancelled.add(scheduled_for)
        elif scheduled_for is None or starts_at < clock.at(first):
            left -= 1

    result = []
    for slot in sorted(wanted, key=lambda slot: slot.starts_at):
        if slot.starts_at not in cancelled:
            left -= 1
        if left < 0:
            break
        result.append(slot)
    return result


def _upcoming(group_id: uuid.UUID) -> list[ColumnElement[bool]]:
    """From today on, and nobody has touched them since they were planned."""
    return [
        Lesson.group_id == group_id,
        Lesson.deleted_at.is_(None),
        Lesson.status == LessonStatus.PLANNED,
        Lesson.scheduled_for == Lesson.starts_at,
        Lesson.starts_at >= clock.at(clock.today()),
    ]


async def drop_lessons(session: AsyncSession, group_id: uuid.UUID, since: date) -> None:
    """The group stops: its planned lessons disappear from the calendar."""
    await session.exec(
        update(Lesson)
        .where(
            Lesson.group_id == group_id,
            Lesson.deleted_at.is_(None),
            Lesson.status == LessonStatus.PLANNED,
            Lesson.starts_at >= clock.at(since),
        )
        .values(deleted_at=clock.now())
    )


async def change_upcoming(
    session: AsyncSession, time: GroupTime, old_room_id: uuid.UUID | None
) -> None:
    """Same weekday and beginning, but another room or end.

    A lesson that had been given another room by hand keeps it.
    """
    lessons = await session.exec(
        select(Lesson.id, Lesson.starts_at, Lesson.room_id).where(
            *_upcoming(time.group_id)
        )
    )
    for lesson_id, starts_at, room_id in lessons.all():
        day = clock.local_date(starts_at)
        if not slots([time], day, day) or starts_at != clock.at(day, time.start_time):
            continue
        values = {"ends_at": clock.at(day, time.end_time)}
        if room_id == old_room_id:
            values["room_id"] = time.room_id
        await session.exec(update(Lesson).where(Lesson.id == lesson_id).values(values))


async def plan_group(session: AsyncSession, group: Group) -> None:
    """Make the coming lessons match the schedule. The caller commits.

    Lessons that were held, moved or cancelled by somebody are left alone.
    """
    await session.flush()
    wanted = await _wanted(session, group)

    upcoming = await session.exec(
        select(Lesson.id, Lesson.starts_at).where(*_upcoming(group.id))
    )
    until = clock.at(clock.today() + AHEAD + clock.DAY)
    outdated = [
        lesson_id
        for lesson_id, starts_at in upcoming
        # A lesson may be planned by hand for a later day than this job looks at.
        if starts_at not in wanted and (starts_at < until or _is_over(group, starts_at))
    ]
    if outdated:
        await session.exec(
            update(Lesson).where(Lesson.id.in_(outdated)).values(deleted_at=clock.now())
        )
    if not wanted:
        return

    teachers = (
        await session.exec(
            select(GroupTeacher).where(
                GroupTeacher.group_id == group.id,
                or_(
                    GroupTeacher.valid_to.is_(None),
                    GroupTeacher.valid_to >= clock.today() - CATCH_UP,
                ),
            )
        )
    ).all()
    rows = [
        Lesson(
            centre_id=group.centre_id,
            group_id=group.id,
            starts_at=slot.starts_at,
            ends_at=slot.ends_at,
            scheduled_for=slot.starts_at,
            room_id=slot.room_id,
            teacher_id=_teacher_on(teachers, clock.local_date(slot.starts_at)),
        ).model_dump()
        for slot in wanted.values()
    ]
    await session.exec(insert(Lesson).values(rows).on_conflict_do_nothing())


def _is_over(group: Group, starts_at: datetime) -> bool:
    return group.status is not GroupStatus.ACTIVE or (
        group.ends_on is not None and clock.local_date(starts_at) > group.ends_on
    )


def _teacher_on(teachers: list[GroupTeacher], day: date) -> uuid.UUID | None:
    for teacher in teachers:
        if teacher.valid_from <= day and (
            teacher.valid_to is None or day <= teacher.valid_to
        ):
            return teacher.membership_id
    return None


async def plan_centre(session: AsyncSession) -> None:
    """All groups of the centre the session is bound to, one transaction for each."""
    statement = select(Group.id).where(Group.status == GroupStatus.ACTIVE)
    for group_id in (await session.exec(statement)).all():
        # Read again under the lock: somebody may be changing the group right now.
        locked = select(Group).where(Group.id == group_id).with_for_update()
        locked = locked.execution_options(populate_existing=True)
        group = (await session.exec(locked)).first()
        if group is not None:
            await plan_group(session, group)
        await session.commit()
