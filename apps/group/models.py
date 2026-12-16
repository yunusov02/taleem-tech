import uuid
from datetime import date, time
from decimal import Decimal
from typing import Optional

from sqlalchemy import CheckConstraint, Index, text
from sqlmodel import Field

from apps.auth.models import Membership
from apps.branch.models import Branch
from apps.course.models import Course
from apps.db.basemodel import (
    MONEY,
    CentreOwned,
    SoftDelete,
    Table,
    choice,
    reference,
    related,
)
from apps.room.models import Room
from apps.student.models import Student
from apps.types import GroupStatus, PriceType, WaitlistStatus, Weekday


class Group(Table, CentreOwned, SoftDelete, table=True):
    __tablename__ = "groups"
    __table_args__ = (
        CheckConstraint("price >= 0", name="price"),
        CheckConstraint("max_students > 0", name="max_students"),
        CheckConstraint("ends_on >= started_on", name="dates"),
        CheckConstraint(
            "price_type <> 'course' OR lessons_total > 0", name="course_length"
        ),
    )

    name: str = Field(max_length=50, nullable=False)
    branch_id: uuid.UUID = reference("branch.id")
    course_id: uuid.UUID = reference("course.id")
    status: GroupStatus = Field(
        default=GroupStatus.ACTIVE, sa_type=choice(GroupStatus), nullable=False
    )

    max_students: int | None = Field(default=None)
    started_on: date | None = Field(default=None)
    ends_on: date | None = Field(default=None)
    lessons_total: int | None = Field(default=None)  # needed for a price per course

    price: Decimal = Field(default=Decimal(0), sa_type=MONEY, nullable=False)
    price_type: PriceType = Field(
        default=PriceType.MONTHLY, sa_type=choice(PriceType), nullable=False
    )
    created_by_id: uuid.UUID | None = reference("membership.id", optional=True)

    course: Course = related()
    branch: Branch = related()
    # The row of group_teacher without an end date. The index allows only one.
    current_teacher: Optional["GroupTeacher"] = related(
        viewonly=True,
        uselist=False,
        primaryjoin="and_(Group.id == GroupTeacher.group_id, "
        "GroupTeacher.valid_to.is_(None))",
    )
    times: list["GroupTime"] = related(
        back_populates="group",
        primaryjoin="and_(Group.id == GroupTime.group_id, "
        "GroupTime.deleted_at.is_(None))",
        order_by="GroupTime.start_time",
    )

    @property
    def teacher(self) -> Membership | None:
        """Needs `current_teacher.membership.user` to be loaded."""
        return self.current_teacher.membership if self.current_teacher else None


class GroupTeacher(Table, CentreOwned, table=True):
    """Who taught the group and when. `valid_to` is the last day, inclusive."""

    __tablename__ = "group_teacher"
    __table_args__ = (
        Index(
            "uq_group_teacher_current",
            "group_id",
            unique=True,
            postgresql_where=text("valid_to IS NULL"),
        ),
        CheckConstraint("valid_to >= valid_from", name="dates"),
    )

    group_id: uuid.UUID = reference("groups.id")
    membership_id: uuid.UUID = reference("membership.id")
    valid_from: date = Field(nullable=False)
    valid_to: date | None = Field(default=None)

    membership: Membership = related()


class GroupTime(Table, CentreOwned, SoftDelete, table=True):
    """A weekly lesson. A changed schedule is a new row, so old months stay right."""

    __tablename__ = "group_time"
    __table_args__ = (
        CheckConstraint("end_time > start_time", name="times"),
        CheckConstraint("valid_to >= valid_from", name="dates"),
    )

    group_id: uuid.UUID = reference("groups.id")
    room_id: uuid.UUID | None = reference("room.id", optional=True)
    weekday: Weekday = Field(sa_type=choice(Weekday), nullable=False)
    start_time: time = Field(nullable=False)
    end_time: time = Field(nullable=False)
    valid_from: date | None = Field(default=None)  # empty: from the very beginning
    valid_to: date | None = Field(default=None)  # the last day, inclusive

    group: Group = related(back_populates="times")
    room: Room | None = related()


class WaitlistEntry(Table, CentreOwned, SoftDelete, table=True):
    """A student waiting for a place in a group, or for any group of a course."""

    __tablename__ = "waitlist_entry"
    __table_args__ = (
        CheckConstraint("num_nonnulls(group_id, course_id) = 1", name="target"),
        Index(
            "uq_waitlist_entry_waiting",
            "student_id",
            "group_id",
            "course_id",
            unique=True,
            postgresql_nulls_not_distinct=True,
            postgresql_where=text("deleted_at IS NULL AND status = 'waiting'"),
        ),
    )

    student_id: uuid.UUID = reference("student.id")
    group_id: uuid.UUID | None = reference("groups.id", optional=True)
    course_id: uuid.UUID | None = reference("course.id", optional=True)
    status: WaitlistStatus = Field(
        default=WaitlistStatus.WAITING, sa_type=choice(WaitlistStatus), nullable=False
    )
    note: str | None = Field(default=None)

    student: Student = related()
    group: Group | None = related()
    course: Course | None = related()
