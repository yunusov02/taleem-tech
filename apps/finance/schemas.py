import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import Field, field_validator, model_validator

from apps import clock
from apps.schemas import Input, Money, Output, PositiveMoney, Price, Reference, partial
from apps.types import (
    CashCategory,
    ExpenseFrequency,
    PaymentMethod,
    PayrollLineKind,
    PayrollStatus,
)

# Written only together with their documents.
AUTOMATIC = {CashCategory.STUDENT_PAYMENT, CashCategory.SALARY}
EXPENSES = set(CashCategory) - AUTOMATIC - {CashCategory.OTHER_INCOME}


class OpenShiftInput(Input):
    branch_id: uuid.UUID
    opening_cash: Price = Decimal(0)


class CloseShiftInput(Input):
    counted_cash: Price
    note: str | None = None


class ShiftRead(Output):
    id: uuid.UUID
    branch_id: uuid.UUID
    cashier: Reference
    opened_at: datetime
    opening_cash: Money
    closed_at: datetime | None
    expected_cash: Money | None
    counted_cash: Money | None
    note: str | None


class CashEntryInput(Input):
    """Other income, or an expense. Payments and salaries write their own entries."""

    branch_id: uuid.UUID
    category: CashCategory
    amount: PositiveMoney  # the sign follows from the category
    method: PaymentMethod
    description: str | None = Field(default=None, max_length=500)
    expense_template_id: uuid.UUID | None = None

    @field_validator("category")
    @classmethod
    def _written_by_hand(cls, category: CashCategory) -> CashCategory:
        if category in AUTOMATIC:
            raise ValueError("This entry is created by a payment or a payroll")
        return category


class ReverseInput(Input):
    reason: str = Field(min_length=1, max_length=500)


class CashEntryRead(Output):
    id: uuid.UUID
    branch_id: uuid.UUID
    shift_id: uuid.UUID | None
    category: CashCategory
    amount: Money
    method: PaymentMethod
    occurred_at: datetime
    description: str | None
    payment_id: uuid.UUID | None
    payroll_id: uuid.UUID | None
    expense_template_id: uuid.UUID | None
    reverses_id: uuid.UUID | None


class ExpenseTemplateInput(Input):
    branch_id: uuid.UUID
    name: str = Field(min_length=2, max_length=100)
    amount: PositiveMoney
    frequency: ExpenseFrequency = ExpenseFrequency.MONTHLY
    category: CashCategory = CashCategory.OTHER_EXPENSE
    description: str | None = None
    is_active: bool = True

    @field_validator("category")
    @classmethod
    def _is_an_expense(cls, category: CashCategory) -> CashCategory:
        if category not in EXPENSES:
            raise ValueError("Not a category of expenses")
        return category


ExpenseTemplateUpdate = partial(
    "ExpenseTemplateUpdate", ExpenseTemplateInput, exclude={"branch_id", "category"}
)


class ExpenseTemplateRead(Output):
    id: uuid.UUID
    branch_id: uuid.UUID
    name: str
    amount: Money
    frequency: ExpenseFrequency
    category: CashCategory
    description: str | None
    is_active: bool


class PayrollLineInput(Input):
    kind: PayrollLineKind
    amount: Money  # minus for a penalty or an advance
    group_id: uuid.UUID | None = None
    description: str | None = None

    @model_validator(mode="after")
    def _sign_fits_the_kind(self):
        negative = self.kind in (PayrollLineKind.PENALTY, PayrollLineKind.ADVANCE)
        if self.amount == 0 or (self.amount < 0) != negative:
            raise ValueError("A penalty or an advance is below zero, the rest is above")
        return self


class PayrollInput(Input):
    staff_id: uuid.UUID
    period: date  # any day of the month
    lines: list[PayrollLineInput] = Field(min_length=1)

    @field_validator("period")
    @classmethod
    def _first_day(cls, period: date) -> date:
        return clock.month_of(period)


class PayrollUpdate(Input):
    lines: list[PayrollLineInput] = Field(min_length=1)


class PayInput(Input):
    branch_id: uuid.UUID  # whose money it is
    method: PaymentMethod


class PayrollLineRead(Output):
    id: uuid.UUID
    kind: PayrollLineKind
    amount: Money
    group_id: uuid.UUID | None
    description: str | None


class PayrollRead(Output):
    id: uuid.UUID
    staff: Reference
    period: date
    status: PayrollStatus
    approved_at: datetime | None
    paid_at: datetime | None
    total: Money
    lines: list[PayrollLineRead]
