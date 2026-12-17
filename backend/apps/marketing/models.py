import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Index, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from apps.auth.models import Membership
from apps.branch.models import Branch
from apps.course.models import Course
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
from apps.lessons.models import Lesson
from apps.student.models import Student
from apps.types import LeadSource, LeadStageKind, LeadTaskKind, LostReason


class Campaign(Table, CentreOwned, SoftDelete, table=True):
    """An advertisement. Whoever comes through its links becomes a lead of it."""

    name: str = Field(max_length=100, nullable=False)
    # The mark in the links: ?start=, /a/..., utm_campaign. The whole system has one
    # bot and one site, so it also says which centre this is.
    code: str = Field(max_length=20, nullable=False, unique=True)
    # What the new lead gets.
    branch_id: uuid.UUID = reference("branch.id")
    course_id: uuid.UUID | None = reference("course.id", optional=True)
    source: LeadSource = Field(sa_type=choice(LeadSource), nullable=False)
    budget: Decimal = Field(default=Decimal(0), sa_type=MONEY, nullable=False)
    starts_on: date | None = Field(default=None)
    ends_on: date | None = Field(default=None)

    branch: Branch = related()
    course: Course | None = related()


class LeadStage(Table, CentreOwned, SoftDelete, table=True):
    """A column of the kanban board. Every centre arranges its own."""

    __tablename__ = "lead_stage"
    __table_args__ = (Index("ix_lead_stage_order", "centre_id", "position"),)

    name: str = Field(max_length=50, nullable=False)
    position: int = Field(nullable=False)
    kind: LeadStageKind = Field(
        default=LeadStageKind.OPEN, sa_type=choice(LeadStageKind), nullable=False
    )


class Lead(Table, CentreOwned, SoftDelete, table=True):
    __table_args__ = (
        Index("ix_lead_list", "centre_id", "created_at"),
        Index("ix_lead_phone", "centre_id", "phone_number"),
    )

    name: str | None = Field(default=None, max_length=200)
    phone_number: str = Field(max_length=20, nullable=False)
    notes: str | None = Field(default=None)
    source: LeadSource = Field(
        default=LeadSource.TELEGRAM, sa_type=choice(LeadSource), nullable=False
    )

    branch_id: uuid.UUID = reference("branch.id")
    stage_id: uuid.UUID = reference("lead_stage.id")
    course_id: uuid.UUID | None = reference("course.id", optional=True)
    campaign_id: uuid.UUID | None = reference("campaign.id", optional=True)
    assigned_to_id: uuid.UUID | None = reference("membership.id", optional=True)
    created_by_id: uuid.UUID | None = reference("membership.id", optional=True)

    lost_reason: LostReason | None = Field(default=None, sa_type=choice(LostReason))
    lost_comment: str | None = Field(default=None)
    student_id: uuid.UUID | None = reference("student.id", optional=True)
    # The student whose link they have followed, or who has told them about us.
    referred_by_id: uuid.UUID | None = reference("student.id", optional=True)

    custom_values: dict[str, Any] = Field(
        default_factory=dict, sa_type=JSONB, nullable=False
    )

    branch: Branch = related()
    stage: LeadStage = related()
    course: Course | None = related()
    campaign: Campaign | None = related()
    referred_by: Student | None = related(foreign_keys="Lead.referred_by_id")
    assigned_to: Membership | None = related(foreign_keys="Lead.assigned_to_id")


class LeadStageChange(Table, CentreOwned, table=True):
    """History of a lead. The first row has no `from_stage_id`."""

    __tablename__ = "lead_stage_change"

    lead_id: uuid.UUID = reference("lead.id")
    from_stage_id: uuid.UUID | None = reference("lead_stage.id", optional=True)
    to_stage_id: uuid.UUID = reference("lead_stage.id")
    created_by_id: uuid.UUID | None = reference("membership.id", optional=True)


class LeadTask(Table, CentreOwned, SoftDelete, table=True):
    """Something to do about a lead. A trial also has the lesson they will visit."""

    __tablename__ = "lead_task"
    __table_args__ = (
        Index(
            "ix_lead_task_todo",
            "assigned_to_id",
            "due_at",
            postgresql_where=text("done_at IS NULL AND deleted_at IS NULL"),
        ),
    )

    lead_id: uuid.UUID = reference("lead.id")
    assigned_to_id: uuid.UUID = reference("membership.id")
    kind: LeadTaskKind = Field(sa_type=choice(LeadTaskKind), nullable=False)
    due_at: datetime = Field(sa_type=TIMESTAMP, nullable=False)
    note: str | None = Field(default=None)
    done_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)
    result: str | None = Field(default=None)
    lesson_id: uuid.UUID | None = reference("lesson.id", optional=True)

    lead: Lead = related()
    assigned_to: Membership = related()
    lesson: Lesson | None = related()
