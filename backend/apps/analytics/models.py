import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from apps import clock
from apps.auth.models import Membership
from apps.db.basemodel import (
    TIMESTAMP,
    CentreOwned,
    SoftDelete,
    Table,
    reference,
    related,
)


class StudentContact(Table, CentreOwned, SoftDelete, table=True):
    """Somebody has spoken with a student who may leave, or with the parents."""

    __tablename__ = "student_contact"

    student_id: uuid.UUID = reference("student.id")
    note: str = Field(max_length=500, nullable=False)
    # Until this day the student is not in the list of those to call.
    quiet_until: date = Field(nullable=False)
    created_by_id: uuid.UUID | None = reference("membership.id", optional=True)

    created_by: Membership | None = related()


class RiskCheck(Table, CentreOwned, table=True):
    """Whether the list of those who may leave was right: backtest.py. One for a centre,
    written anew every week."""

    __tablename__ = "risk_check"
    __table_args__ = (Index("uq_risk_check_centre", "centre_id", unique=True),)

    checked_at: datetime = Field(
        default_factory=clock.now, sa_type=TIMESTAMP, nullable=False
    )
    # The list as it would have been on these days, and who has left since.
    first_day: date = Field(nullable=False)
    last_day: date = Field(nullable=False)
    left: int = Field(nullable=False)
    listed: int = Field(nullable=False)
    caught: int = Field(nullable=False)  # of those who left, how many were listed

    # With as long a list made by what was learnt. Empty: too little to learn from.
    caught_by_model: int | None = Field(default=None)
    # Empty: the rules were as good, so they stay.
    model: dict[str, Any] | None = Field(default=None, sa_type=JSONB)
    listed_from: float | None = Field(default=None)
    high_from: float | None = Field(default=None)


class Benchmark(Table, table=True):
    """What is usual among the centres that take part. It belongs to none of them, and
    the numbers of a single centre are not here: compare.py."""

    __tablename__ = "benchmark"

    month: date = Field(unique=True, nullable=False)  # the last of three
    centres: int = Field(default=0, nullable=False)
    figures: dict[str, Any] = Field(default_factory=dict, sa_type=JSONB, nullable=False)
