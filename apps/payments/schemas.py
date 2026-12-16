import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from apps.schemas import Input, Money, Output, PositiveMoney, Reference
from apps.types import LedgerKind, PaymentKind, PaymentMethod, PaymentStatus


class PaymentInput(Input):
    """Who took the money, and when, is decided by the server."""

    student_id: uuid.UUID
    amount: PositiveMoney
    method: PaymentMethod
    branch_id: uuid.UUID | None = None  # left out: the student's branch
    comment: str | None = Field(default=None, max_length=500)


class CancelPaymentInput(Input):
    reason: str = Field(min_length=1, max_length=500)


class PaymentRead(Output):
    id: uuid.UUID
    kind: PaymentKind
    amount: Money
    method: PaymentMethod
    status: PaymentStatus
    comment: str | None
    paid_at: datetime
    branch_id: uuid.UUID
    shift_id: uuid.UUID | None
    student: Reference
    created_by: Reference | None
    cancelled_at: datetime | None
    cancel_reason: str | None


class CorrectionInput(Input):
    """Changes a balance by hand. Plus is in favour of the student."""

    kind: Literal[LedgerKind.BONUS, LedgerKind.ADJUSTMENT]
    amount: Annotated[Money, Field(description="Not zero; a bonus is above zero")]
    description: str = Field(min_length=3, max_length=500)

    @model_validator(mode="after")
    def _has_a_meaning(self):
        if self.amount == 0 or (self.kind is LedgerKind.BONUS and self.amount < 0):
            raise ValueError("`amount` must not be zero, and a bonus is above zero")
        return self


class LedgerRead(Output):
    id: uuid.UUID
    kind: LedgerKind
    amount: Money
    occurred_on: date
    period: date | None
    description: str | None
    group_id: uuid.UUID | None
    lesson_id: uuid.UUID | None
    payment_id: uuid.UUID | None
    reverses_id: uuid.UUID | None
    created_at: datetime


class Statement(Output):
    balance: Money  # below zero: the student owes the centre
    items: list[LedgerRead]
    total: int
