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

Month = Annotated[date, AfterValidator(clock.month_of)]  # any day of the month

# Written only together with their documents.
AUTOMATIC = {CashCategory.STUDENT_PAYMENT, CashCategory.SALARY}
INCOME = {CashCategory.STUDENT_PAYMENT, CashCategory.OTHER_INCOME}
NOT_PROFIT = {CashCategory.TRANSFER, CashCategory.OWNER_IN, CashCategory.OWNER_OUT}
EXPENSES = set(CashCategory) - AUTOMATIC - INCOME - NOT_PROFIT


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
    # For which month. Without it: for the month in which it is paid.
    period: Month | None = None

    @field_validator("category")
    @classmethod
    def _written_by_hand(cls, category: CashCategory) -> CashCategory:
        if category in AUTOMATIC or category is CashCategory.TRANSFER:
            raise ValueError("This entry is created together with its document")
        return category


class CashPlace(Input):
    branch_id: uuid.UUID
    method: PaymentMethod


class TransferInput(Input):
    """Cash is taken to the bank, or to another branch."""

    source: CashPlace
    target: CashPlace
    amount: PositiveMoney
    description: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _moves(self):
        if self.source == self.target:
            raise ValueError("The money stays where it is")
        return self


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
    period: date | None
    about: str | None  # the student or the colleague
    created_by: Reference | None
    payment_id: uuid.UUID | None
    payroll_id: uuid.UUID | None
    expense_template_id: uuid.UUID | None
    reverses_id: uuid.UUID | None


class CashBalance(Output):
    branch_id: uuid.UUID
    method: PaymentMethod
    amount: Money


class CashSummary(Output):
    """Of the entries that the filters have left, without transfers."""

    income: Money
    expense: Money
    balances: list[CashBalance]  # now, whatever the filters are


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
    paid_on: date | None = None  # the last time
    is_due: bool = False  # nobody has paid in this month (week, quarter...) yet


class BudgetLine(Input):
    category: CashCategory
    amount: PositiveMoney

    @field_validator("category")
    @classmethod
    def _is_profit(cls, category: CashCategory) -> CashCategory:
        if category in NOT_PROFIT:
            raise ValueError("It is neither income nor expense")
        return category


class BudgetInput(Input):
    month: Month
    branch_id: uuid.UUID | None = None  # the whole centre
    lines: list[BudgetLine]

    @field_validator("lines")
    @classmethod
    def _once_each(cls, lines: list[BudgetLine]) -> list[BudgetLine]:
        if len({line.category for line in lines}) != len(lines):
            raise ValueError("A category is listed twice")
        return lines


class ProfitRow(Output):
    category: CashCategory  # `student_payment`: what the lessons cost
    is_income: bool
    amount: Money
    previous: Money  # a month earlier
    plan: Money | None


class ProfitMonth(Output):
    month: date
    income: Money
    expense: Money


class ProfitRead(Output):
    month: date
    income: Money
    expense: Money
    profit: Money
    received: Money  # what students have really paid in this month
    common_salaries: Money  # of one branch: pay that belongs to no branch
    rows: list[ProfitRow]
    months: list[ProfitMonth]


class GroupProfit(Output):
    id: uuid.UUID
    name: str
    students: int
    max_students: int | None
    lessons: int
    income: Money
    teacher: Money
    common: Money  # its part of rent, the office and so on
    profit: Money


class GroupProfits(Output):
    month: date
    common: Money
    groups: list[GroupProfit]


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
