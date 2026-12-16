"""The weekly schedule of a group turned into calendar dates."""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import ColumnElement, or_
from sqlmodel import select

from apps import clock
from apps.group.models import Group, GroupTime
from apps.types import GroupStatus, Weekday

WEEKDAYS = list(Weekday)
RUNNING = (GroupStatus.FORMING, GroupStatus.ACTIVE)


@dataclass(frozen=True)
class Slot:
    starts_at: datetime
    ends_at: datetime
    room_id: uuid.UUID | None


def slots(times: Iterable[GroupTime], first: date, last: date) -> list[Slot]:
    """Every lesson the schedule asks for between two days, both inclusive."""
    times = list(times)
    result = []
    for offset in range((last - first).days + 1):
        day = first + timedelta(days=offset)
        for time in times:
            if (
                time.weekday is WEEKDAYS[day.weekday()]
                and (time.valid_from is None or time.valid_from <= day)
                and (time.valid_to is None or day <= time.valid_to)
            ):
                result.append(
                    Slot(
                        clock.at(day, time.start_time),
                        clock.at(day, time.end_time),
                        time.room_id,
                    )
                )
    return result


def in_use() -> list[ColumnElement[bool]]:
    """Conditions for the times of running groups that are still valid."""
    running = select(Group.id).where(
        Group.status.in_(RUNNING), Group.deleted_at.is_(None)
    )
    return [
        GroupTime.deleted_at.is_(None),
        or_(GroupTime.valid_to.is_(None), GroupTime.valid_to >= clock.today()),
        GroupTime.group_id.in_(running),
    ]
