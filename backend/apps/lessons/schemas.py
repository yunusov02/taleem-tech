import uuid
from datetime import date, datetime

from pydantic import AwareDatetime, Field, field_validator, model_validator

from apps import clock
from apps.schemas import Input, Output, Reference, partial
from apps.types import AttendanceStatus, LessonStatus


class LessonInput(Input):
    group_id: uuid.UUID
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    room_id: uuid.UUID | None = None
    teacher_id: uuid.UUID | None = None  # staff; left out: the group's teacher
    topic_id: uuid.UUID | None = None
    is_bonus: bool = False

    @model_validator(mode="after")
    def _ends_later(self):
        same_day = clock.local_date(self.starts_at) == clock.local_date(self.ends_at)
        if self.ends_at <= self.starts_at or not same_day:
            raise ValueError("`ends_at` must be later than `starts_at`, the same day")
        return self


class MoveLessonInput(Input):
    starts_at: AwareDatetime
    ends_at: AwareDatetime | None = None  # left out: as long as before
    room_id: uuid.UUID | None = None  # left out: the same room


class _LessonChanges(Input):
    room_id: uuid.UUID | None
    substitute_teacher_id: uuid.UUID | None
    topic_id: uuid.UUID | None
    is_bonus: bool


LessonUpdate = partial("LessonUpdate", _LessonChanges)


class TopicInput(Input):
    topic_id: uuid.UUID | None


class LessonRead(Output):
    id: uuid.UUID
    group: Reference
    starts_at: datetime
    ends_at: datetime
    status: LessonStatus
    cancel_reason: str | None
    is_bonus: bool
    room: Reference | None
    teacher: Reference | None
    substitute_teacher: Reference | None
    topic: Reference | None


class RosterRow(Output):
    student: Reference
    status: AttendanceStatus | None  # empty: not marked yet
    note: str | None
    grade: int | None
    arrived_at: datetime | None = None  # by the screen at the entrance
    suggested: AttendanceStatus | None = None


class Guest(Output):
    name: str | None
    note: str | None


class LessonDetail(LessonRead):
    roster: list[RosterRow] = []
    guests: list[Guest] = []  # leads who come to a trial


class CancelInput(Input):
    reason: str = Field(min_length=1, max_length=500)


class Mark(Input):
    student_id: uuid.UUID
    status: AttendanceStatus
    note: str | None = None
    grade: int | None = Field(default=None, ge=1, le=5)

    @model_validator(mode="after")
    def _grade_for_work(self):
        here = (AttendanceStatus.PRESENT, AttendanceStatus.LATE)
        if self.grade is not None and self.status not in here:
            raise ValueError("Only somebody who was there can have a grade")
        return self


class AttendanceInput(Input):
    marks: list[Mark] = Field(min_length=1)

    @field_validator("marks")
    @classmethod
    def _one_mark_each(cls, marks: list[Mark]) -> list[Mark]:
        if len({mark.student_id for mark in marks}) != len(marks):
            raise ValueError("A student is listed twice")
        return marks


class StudentAttendanceRead(Output):
    lesson_id: uuid.UUID
    group: Reference
    starts_at: datetime
    status: AttendanceStatus
    note: str | None
    grade: int | None


class HolidayInput(Input):
    name: str = Field(min_length=2, max_length=100)
    starts_on: date
    ends_on: date  # inclusive

    @model_validator(mode="after")
    def _reasonable(self):
        if not 0 <= (self.ends_on - self.starts_on).days < 100:
            raise ValueError("`ends_on` must be within 100 days after `starts_on`")
        return self


class HolidayRead(Output):
    id: uuid.UUID
    name: str
    starts_on: date
    ends_on: date
