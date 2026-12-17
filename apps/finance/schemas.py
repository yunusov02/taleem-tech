import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, Field, field_validator, model_validator

from apps import clock
from apps.schemas import Input, Money, Output, PositiveMoney, Price, Reference, partial
from apps.types import (
    CashCategory,
    ExpenseFrequency,
    PaymentMethod,
    PayrollLineKind,
    PayrollStatus,
    SalaryKind,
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


class ManualLineInput(Input):
    """Advances are given with money (`/payrolls/advances`), the rest is counted."""

    kind: Literal[PayrollLineKind.BASE, PayrollLineKind.BONUS, PayrollLineKind.PENALTY]
    amount: Money  # minus for a penalty
    group_id: uuid.UUID | None = None
    description: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def _sign_fits_the_kind(self):
        if self.amount == 0 or (self.amount < 0) != (
            self.kind is PayrollLineKind.PENALTY
        ):
            raise ValueError("A penalty is below zero, the rest is above")
        return self


Month = Annotated[date, AfterValidator(clock.month_of)]  # any day of the month


class PayrollInput(Input):
    staff_id: uuid.UUID
    period: Month
    lines: list[ManualLineInput] = Field(min_length=1)


class PayrollUpdate(Input):
    lines: list[ManualLineInput]


class CountInput(Input):
    period: Month
    staff_ids: list[uuid.UUID] | None = None  # everybody who has a rule


class PayInput(Input):
    branch_id: uuid.UUID  # whose money it is
    method: PaymentMethod


class MonthInput(Input):
    period: Month


class PayMonthInput(PayInput):
    period: Month


class Done(Output):
    count: int


class AdvanceInput(PayInput):
    staff_id: uuid.UUID
    period: Month
    amount: PositiveMoney
    description: str | None = Field(default=None, max_length=300)


class RuleName(Output):
    kind: SalaryKind
    value: Money


class PayrollLineRead(Output):
    id: uuid.UUID
    kind: PayrollLineKind
    amount: Money
    group: Reference | None
    description: str | None
    is_counted: bool
    earned_for: date | None
    rule: RuleName | None
    quantity: Money | None


class PayrollRead(Output):
    id: uuid.UUID
    staff: Reference
    period: date
    status: PayrollStatus
    approved_at: datetime | None
    paid_at: datetime | None
    total: Money
    lines: list[PayrollLineRead]


class LessonPayRead(Output):
    id: uuid.UUID
    starts_at: datetime
    is_substitute: bool
    students: int  # who came
    amount: Money


class StudentPayRead(Output):
    name: str
    amount: Money


class EarningRead(Output):
    """One rule in one group: where the money comes from."""

    rule: RuleName
    group: Reference | None
    quantity: Money
    amount: Money
    lessons: list[LessonPayRead]
    students: list[StudentPayRead]


class PayDetails(Output):
    period: date
    payroll: PayrollRead | None  # empty: nothing has been written yet
    earnings: list[EarningRead]
    unmarked: int  # lessons that are not counted until somebody marks them
