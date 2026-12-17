import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Index, text
from sqlmodel import Field

from apps.auth.models import Membership
from apps.course.models import Curriculum
from apps.db.basemodel import (
    MONEY,
    TIMESTAMP,
    CentreOwned,
    SoftDelete,
    Table,
    choice,
    reference,
    related,
)
from apps.group.models import Group
from apps.room.models import Room
from apps.student.models import Student
from apps.types import AttendanceStatus, LessonStatus


class Holiday(Table, CentreOwned, SoftDelete, table=True):
    """Days without lessons, for the whole centre. `ends_on` is inclusive."""

    __table_args__ = (CheckConstraint("ends_on >= starts_on", name="dates"),)

    name: str = Field(max_length=100, nullable=False)
    starts_on: date = Field(nullable=False)
    ends_on: date = Field(nullable=False)


class Lesson(Table, CentreOwned, SoftDelete, table=True):
    __table_args__ = (
        Index(
            "uq_lesson_start",
            "group_id",
            "starts_at",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "uq_lesson_slot",
            "group_id",
            "scheduled_for",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("ix_lesson_calendar", "centre_id", "starts_at"),
        CheckConstraint("ends_at > starts_at", name="times"),
    )

    group_id: uuid.UUID = reference("groups.id", index=False)
    starts_at: datetime = Field(sa_type=TIMESTAMP, nullable=False)
    ends_at: datetime = Field(sa_type=TIMESTAMP, nullable=False)
    # The start in the weekly schedule. Stays the same when the lesson is moved;
    # empty for an extra lesson.
    scheduled_for: datetime | None = Field(default=None, sa_type=TIMESTAMP)

    room_id: uuid.UUID | None = reference("room.id", optional=True)
    teacher_id: uuid.UUID | None = reference("membership.id", optional=True)
    substitute_teacher_id: uuid.UUID | None = reference("membership.id", optional=True)
    topic_id: uuid.UUID | None = reference("curriculum.id", optional=True)

    status: LessonStatus = Field(
        default=LessonStatus.PLANNED, sa_type=choice(LessonStatus), nullable=False
    )
    cancel_reason: str | None = Field(default=None)
    # Cancelled because of it: comes back when the holiday is deleted.
    holiday_id: uuid.UUID | None = reference("holiday.id", optional=True)
    is_bonus: bool = Field(default=False, nullable=False)  # free for everybody
    created_by_id: uuid.UUID | None = reference("membership.id", optional=True)

    group: Group = related()
    room: Room | None = related()
    topic: Curriculum | None = related()
    teacher: Membership | None = related(foreign_keys="Lesson.teacher_id")
    substitute_teacher: Membership | None = related(
        foreign_keys="Lesson.substitute_teacher_id"
    )
    attendance: list["LessonAttendance"] = related(back_populates="lesson")

    @property
    def is_off(self) -> bool:
        """Cancelled, or gone from the schedule: nobody should come."""
        return self.deleted_at is not None or self.status is LessonStatus.CANCELLED


class LessonAttendance(Table, CentreOwned, table=True):
    """The price is copied here when the lesson is marked.

    Later price changes therefore never touch lessons that have already been held.
    Both amounts are for the whole month or course (or one lesson, if the group is
    paid per lesson): billing.py divides them by the number of lessons.
    """

    __tablename__ = "lesson_attendance"
    __table_args__ = (
        Index("uq_lesson_attendance_student", "lesson_id", "student_id", unique=True),
        CheckConstraint("discount BETWEEN 0 AND price", name="discount"),
        CheckConstraint("grade BETWEEN 1 AND 5", name="grade"),
    )

    lesson_id: uuid.UUID = reference("lesson.id", index=False)
    student_id: uuid.UUID = reference("student.id")
    enrollment_id: uuid.UUID = reference("enrollment.id")

    status: AttendanceStatus = Field(sa_type=choice(AttendanceStatus), nullable=False)
    note: str | None = Field(default=None)
    grade: int | None = Field(default=None)  # for the work at this lesson

    price: Decimal = Field(default=Decimal(0), sa_type=MONEY, nullable=False)
    discount: Decimal = Field(default=Decimal(0), sa_type=MONEY, nullable=False)
    is_charged: bool = Field(default=True, nullable=False)

    updated_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)
    marked_by_id: uuid.UUID | None = reference("membership.id", optional=True)

    lesson: Lesson = related(back_populates="attendance")
    student: Student = related()
