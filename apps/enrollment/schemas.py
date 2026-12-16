import uuid
from datetime import date
from typing import Literal

from pydantic import Field, model_validator

from apps.schemas import Input, Money, Output, PositiveMoney, Price, Reference
from apps.types import DiscountKind, EnrollmentStatus, LeftReason


class EnrollmentInput(Input):
    student_id: uuid.UUID
    group_id: uuid.UUID
    joined_on: date | None = None  # today
    price: Price | None = None  # left out: the price of the group


class EnrollmentUpdate(Input):
    price: Price | None = None  # null: back to the price of the group
    status: Literal[EnrollmentStatus.ACTIVE, EnrollmentStatus.FROZEN] | None = None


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
    discounts: list[DiscountRead]
