import uuid
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import CheckConstraint, Index
from sqlmodel import Field

from apps import clock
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
from apps.types import AttendanceStatus, SalaryKind, Weekday


class SalaryRule(Table, CentreOwned, SoftDelete, table=True):
    """How somebody is paid. A person may have several rules at the same time."""

    __tablename__ = "salary_rule"
    __table_args__ = (
        CheckConstraint("value > 0", name="value"),
        CheckConstraint(
            "kind NOT IN ('percent', 'percent_paid') OR value <= 100", name="percent"
        ),
        CheckConstraint("valid_to >= valid_from", name="dates"),
    )

    membership_id: uuid.UUID = reference("membership.id")
    # Empty: all groups of the teacher that have no rule of their own.
    group_id: uuid.UUID | None = reference("groups.id", optional=True)
    kind: SalaryKind = Field(sa_type=choice(SalaryKind), nullable=False)
    value: Decimal = Field(sa_type=MONEY, nullable=False)  # money or percent
    valid_from: date = Field(default_factory=clock.today, nullable=False)
    valid_to: date | None = Field(default=None)  # the last day, inclusive

    group: Group | None = related()


class WorkHours(Table, CentreOwned, table=True):
    """Weekly working hours."""

    __tablename__ = "work_hours"
    __table_args__ = (
        Index("uq_work_hours_day", "membership_id", "weekday", unique=True),
        CheckConstraint("end_time > start_time", name="times"),
    )

    membership_id: uuid.UUID = reference("membership.id", index=False)
    weekday: Weekday = Field(sa_type=choice(Weekday), nullable=False)
    start_time: time = Field(nullable=False)
    end_time: time = Field(nullable=False)


class StaffAttendance(Table, CentreOwned, table=True):
    __tablename__ = "staff_attendance"
    __table_args__ = (
        Index("uq_staff_attendance_day", "membership_id", "day", unique=True),
        Index("ix_staff_attendance_list", "centre_id", "day"),
        CheckConstraint("check_out >= check_in", name="times"),
    )

    membership_id: uuid.UUID = reference("membership.id", index=False)
    day: date = Field(nullable=False)
    status: AttendanceStatus = Field(sa_type=choice(AttendanceStatus), nullable=False)
    check_in: datetime | None = Field(default=None, sa_type=TIMESTAMP)
    check_out: datetime | None = Field(default=None, sa_type=TIMESTAMP)
    note: str | None = Field(default=None)
