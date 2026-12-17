import uuid
from datetime import date, datetime, time
from typing import Literal

from pydantic import Field, model_validator

from apps.schemas import Input, Money, Output, Price, Reference, partial
from apps.types import (
    AttendanceStatus,
    GroupStatus,
    LessonStatus,
    PriceType,
    WaitlistStatus,
    Weekday,
)


class GroupTimeInput(Input):
    weekday: Weekday
    start_time: time
    end_time: time
    room_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _ends_later(self):
        if self.end_time <= self.start_time:
            raise ValueError("`end_time` must be later than `start_time`")
        return self


GroupTimeUpdate = partial("GroupTimeUpdate", GroupTimeInput)


class GroupTimeRead(Output):
    id: uuid.UUID
    weekday: Weekday
    start_time: time
    end_time: time
    valid_from: date | None
    valid_to: date | None
    room: Reference | None


class GroupInput(Input):
    name: str = Field(min_length=2, max_length=50)
    branch_id: uuid.UUID
    course_id: uuid.UUID
    # A group is closed through /close, together with its students and lessons.
    status: Literal[GroupStatus.FORMING, GroupStatus.ACTIVE] = GroupStatus.ACTIVE
    max_students: int | None = Field(default=None, gt=0)
    started_on: date | None = None
    ends_on: date | None = None
    # Left out: the values of the course.
    price: Price | None = None
    price_type: PriceType | None = None
    lessons_total: int | None = Field(default=None, gt=0)

    teacher_id: uuid.UUID | None = None  # staff
    times: list[GroupTimeInput] = []


GroupUpdate = partial(
    "GroupUpdate", GroupInput, exclude={"branch_id", "teacher_id", "times"}
)


class GroupRead(Output):
    id: uuid.UUID
    name: str
    status: GroupStatus
    branch: Reference
    course: Reference
    teacher: Reference | None
    max_students: int | None
    started_on: date | None
    ends_on: date | None
    lessons_total: int | None
    price: Money
    price_type: PriceType


class GroupDetail(GroupRead):
    times: list[GroupTimeRead]
    students_count: int = 0
    waiting_count: int = 0


class CloseInput(Input):
    """`completed`: the course is over. `cancelled`: the group fell apart."""

    status: Literal[GroupStatus.COMPLETED, GroupStatus.CANCELLED]
    last_day: date | None = None  # today


class TeacherInput(Input):
    teacher_id: uuid.UUID  # staff
    since: date | None = None  # today


class GroupTeacherRead(Output):
    membership: Reference
    valid_from: date
    valid_to: date | None


class TimetableRow(Output):
    id: uuid.UUID
    weekday: Weekday
    start_time: time
    end_time: time
    group: Reference
    teacher: Reference | None
    room: Reference | None


class FreePlace(Output):
    """From `start_time` to `end_time` everything that was asked for is free."""

    room: Reference
    start_time: time
    end_time: time


class JournalMark(Output):
    student_id: uuid.UUID
    status: AttendanceStatus
    grade: int | None


class JournalLesson(Output):
    id: uuid.UUID
    starts_at: datetime
    status: LessonStatus
    attendance: list[JournalMark]


class Journal(Output):
    students: list[Reference]
    lessons: list[JournalLesson]


class WaitlistInput(Input):
    """For one group, or for any group of a course."""

    student_id: uuid.UUID
    group_id: uuid.UUID | None = None
    course_id: uuid.UUID | None = None
    note: str | None = None

    @model_validator(mode="after")
    def _one_target(self):
        if (self.group_id is None) == (self.course_id is None):
            raise ValueError("Send either `group_id` or `course_id`")
        return self


class _WaitlistChanges(Input):
    # `enrolled` is set by the enrollment itself.
    status: Literal[WaitlistStatus.WAITING, WaitlistStatus.CANCELLED]
    note: str | None = None


WaitlistUpdate = partial("WaitlistUpdate", _WaitlistChanges)


class WaitingStudent(Reference):
    phone_number: str | None


class WaitlistRead(Output):
    id: uuid.UUID
    student: WaitingStudent
    group: Reference | None
    course: Reference | None
    status: WaitlistStatus
    note: str | None
    created_at: datetime
