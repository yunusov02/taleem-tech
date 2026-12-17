import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Index
from sqlmodel import Field

from apps import clock
from apps.auth.models import Membership
from apps.branch.models import Branch
from apps.db.basemodel import (
    MONEY,
    TIMESTAMP,
    CentreOwned,
    Table,
    choice,
    reference,
    related,
)
from apps.student.models import Student
from apps.types import LedgerKind, PaymentKind, PaymentMethod, PaymentStatus


class Payment(Table, CentreOwned, table=True):
    """Money taken from a student or given back. It is cancelled, never edited."""

    __table_args__ = (
        Index("ix_payment_list", "centre_id", "paid_at"),
        CheckConstraint("amount > 0", name="amount"),
    )

    student_id: uuid.UUID = reference("student.id")
    branch_id: uuid.UUID = reference("branch.id")
    kind: PaymentKind = Field(
        default=PaymentKind.PAYMENT, sa_type=choice(PaymentKind), nullable=False
    )
    amount: Decimal = Field(sa_type=MONEY, nullable=False)
    method: PaymentMethod = Field(sa_type=choice(PaymentMethod), nullable=False)
    status: PaymentStatus = Field(
        default=PaymentStatus.APPROVED, sa_type=choice(PaymentStatus), nullable=False
    )
    comment: str | None = Field(default=None)
    paid_at: datetime = Field(
        default_factory=clock.now, sa_type=TIMESTAMP, nullable=False
    )
    shift_id: uuid.UUID | None = reference("cash_shift.id", optional=True)
    created_by_id: uuid.UUID | None = reference("membership.id", optional=True)

    cancelled_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)
    cancelled_by_id: uuid.UUID | None = reference("membership.id", optional=True)
    cancel_reason: str | None = Field(default=None)

    student: Student = related()
    branch: Branch = related()
    created_by: Membership | None = related(foreign_keys="Payment.created_by_id")


class LedgerEntry(Table, CentreOwned, table=True):
    """A student's account. Balance = sum of amounts; below zero is a debt.

    Plus: the centre owes the student (payment, discount, bonus). Minus: the student
    owes the centre (charge, refund). Rows are never changed or deleted (the database
    rejects it). A mistake is corrected by a row with the opposite amount.
    """

    __tablename__ = "ledger_entry"
    __table_args__ = (
        # INCLUDE lets PostgreSQL compute a balance from the index alone.
        Index("ix_ledger_entry_balance", "student_id", postgresql_include=["amount"]),
        Index("ix_ledger_entry_billing", "group_id", "period"),
        Index("uq_ledger_entry_reverses_id", "reverses_id", unique=True),
        CheckConstraint("amount <> 0", name="amount"),
    )

    student_id: uuid.UUID = reference("student.id", index=False)
    branch_id: uuid.UUID = reference("branch.id")
    kind: LedgerKind = Field(sa_type=choice(LedgerKind), nullable=False)
    amount: Decimal = Field(sa_type=MONEY, nullable=False)
    occurred_on: date = Field(default_factory=clock.today, nullable=False)
    description: str | None = Field(default=None)

    # Filled in for charges and discounts. `period` is the first day of the month,
    # empty if the group is paid for the whole course.
    enrollment_id: uuid.UUID | None = reference("enrollment.id", optional=True)
    group_id: uuid.UUID | None = reference("groups.id", optional=True, index=False)
    lesson_id: uuid.UUID | None = reference("lesson.id", optional=True)
    period: date | None = Field(default=None)

    payment_id: uuid.UUID | None = reference("payment.id", optional=True)
    # The newcomer for whom this bonus is (apps/payments/referral.py).
    referral_id: uuid.UUID | None = reference("student.id", optional=True)
    reverses_id: uuid.UUID | None = reference(
        "ledger_entry.id", optional=True, index=False
    )
    created_by_id: uuid.UUID | None = reference("membership.id", optional=True)

    referral: Student | None = related(foreign_keys="LedgerEntry.referral_id")

    def opposite(
        self, reason: str | None = None, by: uuid.UUID | None = None
    ) -> "LedgerEntry":
        """The row that takes this one back."""
        copied = {"student_id", "branch_id", "kind", "payment_id", "referral_id"}
        return LedgerEntry(
            **self.model_dump(include=copied),
            amount=-self.amount,
            description=reason,
            reverses_id=self.id,
            created_by_id=by,
        )
