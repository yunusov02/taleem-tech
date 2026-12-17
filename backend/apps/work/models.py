import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Index, Numeric, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from apps.auth.models import Membership
from apps.db.basemodel import (
    TIMESTAMP,
    CentreOwned,
    SoftDelete,
    Table,
    choice,
    reference,
    related,
)
from apps.lessons.models import Lesson
from apps.types import KpiMetric, LeaveKind, LeaveStatus


class StaffDocument(Table, CentreOwned, SoftDelete, table=True):
    """A paper that a person has brought: what it is and how long it is good.

    Only these facts. Copies of passports and diplomas are not kept here.
    """

    __tablename__ = "staff_document"
    __table_args__ = (Index("ix_staff_document_ends", "centre_id", "expires_on"),)

    membership_id: uuid.UUID = reference("membership.id")
    name: str = Field(max_length=100, nullable=False)
    number: str | None = Field(default=None, max_length=50)
    expires_on: date | None = Field(default=None)  # the last good day
    note: str | None = Field(default=None, max_length=300)

    member: Membership = related()


class StaffLeave(Table, CentreOwned, SoftDelete, table=True):
    __tablename__ = "staff_leave"
    __table_args__ = (
        CheckConstraint("ends_on >= starts_on", name="dates"),
        Index("ix_staff_leave_days", "centre_id", "starts_on"),
    )

    membership_id: uuid.UUID = reference("membership.id")
    kind: LeaveKind = Field(sa_type=choice(LeaveKind), nullable=False)
    starts_on: date = Field(nullable=False)
    ends_on: date = Field(nullable=False)  # inclusive
    reason: str | None = Field(default=None, max_length=300)
    status: LeaveStatus = Field(
        default=LeaveStatus.ASKED, sa_type=choice(LeaveStatus), nullable=False
    )
    answer: str | None = Field(default=None, max_length=300)
    decided_by_id: uuid.UUID | None = reference("membership.id", optional=True)
    decided_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)

    member: Membership = related(foreign_keys="StaffLeave.membership_id")


class Observation(Table, CentreOwned, SoftDelete, table=True):
    """Somebody has sat in a lesson and says how it went."""

    __table_args__ = (
        Index(
            "uq_observation_lesson",
            "lesson_id",
            "observer_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    lesson_id: uuid.UUID = reference("lesson.id")
    # Who gave the lesson: a substitute may be replaced by another one later.
    membership_id: uuid.UUID = reference("membership.id")
    observer_id: uuid.UUID = reference("membership.id")
    scores: dict[str, int] = Field(sa_type=JSONB, nullable=False)  # 1–5
    average: Decimal = Field(sa_type=Numeric(3, 2), nullable=False)
    good: str | None = Field(default=None)
    advice: str | None = Field(default=None)

    lesson: Lesson = related()
    member: Membership = related(foreign_keys="Observation.membership_id")
    observer: Membership = related(foreign_keys="Observation.observer_id")


class KpiGoal(Table, CentreOwned, table=True):
    """What a teacher should reach in a month. A metric without a row has no goal."""

    __tablename__ = "kpi_goal"
    __table_args__ = (Index("uq_kpi_goal_metric", "centre_id", "metric", unique=True),)

    metric: KpiMetric = Field(sa_type=choice(KpiMetric), nullable=False)
    value: Decimal = Field(sa_type=Numeric(6, 2), nullable=False)
