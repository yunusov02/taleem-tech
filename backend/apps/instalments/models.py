import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Index, text
from sqlmodel import Field

from apps.db.basemodel import (
    MONEY,
    TIMESTAMP,
    CentreOwned,
    Table,
    reference,
    related,
)
from apps.student.models import Student


class InstalmentPlan(Table, CentreOwned, table=True):
    """A debt that is paid in parts, on days that were agreed.

    It is a promise and not money: nothing about it is in the ledger. What has been paid
    of it is worked out from the payments since then (state.py). It is never edited. A new
    agreement closes the one before.
    """

    __tablename__ = "instalment_plan"
    __table_args__ = (
        Index(
            "uq_instalment_plan_open",
            "student_id",
            unique=True,
            postgresql_where=text("closed_at IS NULL"),
        ),
        CheckConstraint("amount > 0", name="amount"),
    )

    student_id: uuid.UUID = reference("student.id")
    amount: Decimal = Field(sa_type=MONEY, nullable=False)  # of all parts
    note: str | None = Field(default=None, max_length=500)
    created_by_id: uuid.UUID | None = reference("membership.id", optional=True)

    closed_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)
    closed_by_id: uuid.UUID | None = reference("membership.id", optional=True)
    is_kept: bool = Field(default=False, nullable=False)  # closed: everything is paid

    student: Student = related()
    parts: list["InstalmentPart"] = related(order_by="InstalmentPart.due_on")


class InstalmentPart(Table, CentreOwned, table=True):
    __tablename__ = "instalment_part"
    __table_args__ = (
        Index("uq_instalment_part_day", "plan_id", "due_on", unique=True),
        CheckConstraint("amount > 0", name="amount"),
    )

    plan_id: uuid.UUID = reference("instalment_plan.id", index=False)
    due_on: date = Field(nullable=False)
    amount: Decimal = Field(sa_type=MONEY, nullable=False)
