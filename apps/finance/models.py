import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import CheckConstraint, Index, text
from sqlmodel import Field

from apps import clock
from apps.auth.models import Membership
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
from apps.hr.models import SalaryRule
from apps.payments.models import Payment
from apps.types import (
    CashCategory,
    ExpenseFrequency,
    PaymentMethod,
    PayrollLineKind,
    PayrollStatus,
)


class CashShift(Table, CentreOwned, table=True):
    """From the moment a cashier opens the cash box until it is counted."""

    __tablename__ = "cash_shift"
    __table_args__ = (
        Index(
            "uq_cash_shift_open",
            "branch_id",
            "cashier_id",
            unique=True,
            postgresql_where=text("closed_at IS NULL"),
        ),
    )

    branch_id: uuid.UUID = reference("branch.id")
    cashier_id: uuid.UUID = reference("membership.id")
    opened_at: datetime = Field(
        default_factory=clock.now, sa_type=TIMESTAMP, nullable=False
    )
    opening_cash: Decimal = Field(default=Decimal(0), sa_type=MONEY, nullable=False)

    closed_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)
    expected_cash: Decimal | None = Field(default=None, sa_type=MONEY)
    counted_cash: Decimal | None = Field(default=None, sa_type=MONEY)
    note: str | None = Field(default=None)

    cashier: Membership = related()


class ExpenseTemplate(Table, CentreOwned, SoftDelete, table=True):
    """A repeating expense, e.g. rent. Money actually spent is in cash_entry."""

    __tablename__ = "expense_template"
    __table_args__ = (CheckConstraint("amount > 0", name="amount"),)

    branch_id: uuid.UUID = reference("branch.id")
    name: str = Field(max_length=100, nullable=False)
    amount: Decimal = Field(sa_type=MONEY, nullable=False)
    frequency: ExpenseFrequency = Field(
        default=ExpenseFrequency.MONTHLY,
        sa_type=choice(ExpenseFrequency),
        nullable=False,
    )
    category: CashCategory = Field(
        default=CashCategory.OTHER_EXPENSE, sa_type=choice(CashCategory), nullable=False
    )
    description: str | None = Field(default=None)
    is_active: bool = Field(default=True, nullable=False)


class CashEntry(Table, CentreOwned, table=True):
    """Every movement of the centre's own money: plus is income, minus is expense.

    Rows are never changed or deleted (the database rejects it). A mistake is
    corrected by a row with the opposite amount and `reverses_id`.
    """

    __tablename__ = "cash_entry"
    __table_args__ = (
        Index("ix_cash_entry_report", "centre_id", "occurred_at"),
        Index("uq_cash_entry_reverses_id", "reverses_id", unique=True),
        CheckConstraint("amount <> 0", name="amount"),
        CheckConstraint("extract(day from period) = 1", name="period"),
    )

    branch_id: uuid.UUID = reference("branch.id")
    shift_id: uuid.UUID | None = reference("cash_shift.id", optional=True)
    amount: Decimal = Field(sa_type=MONEY, nullable=False)
    method: PaymentMethod = Field(sa_type=choice(PaymentMethod), nullable=False)
    category: CashCategory = Field(sa_type=choice(CashCategory), nullable=False)
    occurred_at: datetime = Field(
        default_factory=clock.now, sa_type=TIMESTAMP, nullable=False
    )
    description: str | None = Field(default=None)
    # For which month it is, if not for the one it was paid in. Its first day.
    period: date | None = Field(default=None)

    payment_id: uuid.UUID | None = reference("payment.id", optional=True)
    payroll_id: uuid.UUID | None = reference("payroll.id", optional=True)
    expense_template_id: uuid.UUID | None = reference(
        "expense_template.id", optional=True
    )
    reverses_id: uuid.UUID | None = reference(
        "cash_entry.id", optional=True, index=False
    )
    created_by_id: uuid.UUID | None = reference("membership.id", optional=True)

    payment: Payment | None = related()
    payroll: Optional["Payroll"] = related()
    created_by: Membership | None = related()

    @property
    def about(self) -> str | None:
        """Whose money it is: a student or a colleague."""
        person = self.payment.student if self.payment else None
        if self.payroll is not None:
            person = self.payroll.staff
        return person.name if person else None


class Budget(Table, CentreOwned, table=True):
    """What is planned for a month: income and expenses, as in finance/report.py."""

    __table_args__ = (
        Index(
            "uq_budget_line",
            "centre_id",
            "month",
            "branch_id",
            "category",
            unique=True,
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint("extract(day from month) = 1", name="month"),
        CheckConstraint("amount > 0", name="amount"),
    )

    month: date = Field(nullable=False)
    branch_id: uuid.UUID | None = reference("branch.id", optional=True)  # or all
    category: CashCategory = Field(sa_type=choice(CashCategory), nullable=False)
    amount: Decimal = Field(sa_type=MONEY, nullable=False)


class Payroll(Table, CentreOwned, SoftDelete, table=True):
    """Pay of one person for one month: the sum of its lines."""

    __table_args__ = (
        Index(
            "uq_payroll_period",
            "membership_id",
            "period",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        CheckConstraint("extract(day from period) = 1", name="period"),
    )

    membership_id: uuid.UUID = reference("membership.id", index=False)
    period: date = Field(nullable=False)  # the first day of the month
    status: PayrollStatus = Field(
        default=PayrollStatus.DRAFT, sa_type=choice(PayrollStatus), nullable=False
    )
    approved_by_id: uuid.UUID | None = reference("membership.id", optional=True)
    approved_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)
    paid_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)

    membership: Membership = related(foreign_keys="Payroll.membership_id")
    lines: list["PayrollLine"] = related(
        back_populates="payroll",
        cascade="all, delete-orphan",
        order_by="PayrollLine.created_at",
    )

    @property
    def staff(self) -> Membership:
        return self.membership

    @property
    def total(self) -> Decimal:
        """Needs `lines` to be loaded."""
        return sum((line.amount for line in self.lines), Decimal(0))


class PayrollLine(Table, CentreOwned, table=True):
    __tablename__ = "payroll_line"
    __table_args__ = (CheckConstraint("amount <> 0", name="amount"),)

    payroll_id: uuid.UUID = reference("payroll.id")
    kind: PayrollLineKind = Field(sa_type=choice(PayrollLineKind), nullable=False)
    amount: Decimal = Field(sa_type=MONEY, nullable=False)  # minus: penalty, advance
    group_id: uuid.UUID | None = reference("groups.id", optional=True)
    description: str | None = Field(default=None)

    # Counted by the system (finance/pay.py), not written by a person.
    is_counted: bool = Field(default=False, nullable=False)
    earned_for: date | None = Field(default=None, index=True)  # the first of the month
    rule_id: uuid.UUID | None = reference("salary_rule.id", optional=True)
    quantity: Decimal | None = Field(default=None, sa_type=MONEY)  # lessons, hours...
    # An advance: the money that was given then.
    cash_entry_id: uuid.UUID | None = reference("cash_entry.id", optional=True)

    payroll: Payroll = related(back_populates="lines")
    group: Group | None = related()
    rule: SalaryRule | None = related()
