import uuid
from datetime import date

from pydantic import Field, field_validator, model_validator

from apps import clock
from apps.schemas import (
    Input,
    Money,
    Output,
    PositiveMoney,
    Price,
    Reference,
    partial,
)
from apps.types import (
    DiscountKind,
    DiscountReason,
    EnrollmentStatus,
    FreezeReason,
    LeftReason,
)


class EnrollmentInput(Input):
    student_id: uuid.UUID
    group_id: uuid.UUID
    joined_on: date | None = None  # today
    price: Price | None = None  # left out: the price of the group
    promo_code: str | None = Field(default=None, max_length=30)


class EnrollmentUpdate(Input):
    price: Price | None = Field(description="null: back to the price of the group")


class FreezeInput(Input):
    starts_on: date | None = None  # today
    ends_on: date | None = None  # the last day; left out: until it is ended by hand
    comment: str | None = Field(default=None, max_length=500)


class PromoCodeInput(Input):
    code: str = Field(min_length=1, max_length=30)


class LeaveInput(Input):
    left_on: date | None = None  # the last day in the group; today
    reason: LeftReason = LeftReason.UNKNOWN
    comment: str | None = None
    completed: bool = False  # finished the course instead of leaving it


class TransferInput(Input):
    group_id: uuid.UUID
    since: date | None = None  # the first day in the new group; today
    comment: str | None = None


class DiscountInput(Input):
    kind: DiscountKind
    value: PositiveMoney
    valid_from: date | None = None  # today; an earlier day changes past charges too
    valid_to: date | None = None
    reason: str | None = None

    @model_validator(mode="after")
    def _at_most_everything(self):
        if self.kind is DiscountKind.PERCENT and self.value > 100:
            raise ValueError("A discount cannot be more than 100%")
        return self


class DiscountUpdate(Input):
    valid_to: date | None = Field(description="The last day, inclusive")


class DiscountRuleInput(Input):
    reason: DiscountReason
    name: str = Field(min_length=2, max_length=100)
    kind: DiscountKind
    value: PositiveMoney
    is_active: bool = True
    starts_on: date = Field(default_factory=clock.today)
    for_everyone: bool = Field(default=False, description="Siblings: the first one too")
    months: int | None = Field(
        default=None, ge=1, le=24, description="Paid ahead, or how long a code lasts"
    )
    code: str | None = Field(default=None, pattern=r"^[A-Za-z0-9-]{3,30}$")
    ends_on: date | None = Field(default=None, description="A code works until then")
    max_uses: int | None = Field(default=None, ge=1, description="Students per code")

    @field_validator("code", mode="after")
    @classmethod
    def _in_capitals(cls, code: str | None) -> str | None:
        return code and code.upper()

    @model_validator(mode="after")
    def _makes_sense(self):
        if self.kind is DiscountKind.PERCENT and self.value > 100:
            raise ValueError("A discount cannot be more than 100%")
        if (self.reason is DiscountReason.PROMO) != (self.code is not None):
            raise ValueError("`code` is for a promo code, and only for it")
        if self.reason is DiscountReason.PREPAYMENT and self.months is None:
            raise ValueError("`months`: for how long is it paid ahead?")
        return self


DiscountRuleUpdate = partial(
    "DiscountRuleUpdate", DiscountRuleInput, exclude={"reason", "code"}
)


class DiscountRuleRead(Output):
    id: uuid.UUID
    reason: DiscountReason
    name: str
    kind: DiscountKind
    value: Money
    is_active: bool
    starts_on: date
    for_everyone: bool
    months: int | None
    code: str | None
    ends_on: date | None
    max_uses: int | None
    used: int  # students who have had it


class FreezeRead(Output):
    starts_on: date
    ends_on: date | None
    reason: FreezeReason
    comment: str | None


class DiscountRead(Output):
    id: uuid.UUID
    kind: DiscountKind
    value: Money
    valid_from: date
    valid_to: date | None
    reason: str | None


class EnrollmentRead(Output):
    id: uuid.UUID
    student: Reference
    group: Reference
    status: EnrollmentStatus
    joined_on: date
    left_on: date | None
    left_reason: LeftReason | None
    left_comment: str | None
    transferred_from_id: uuid.UUID | None
    price: Money | None
    freeze: FreezeRead | None  # the present one, or the next
    discounts: list[DiscountRead]
