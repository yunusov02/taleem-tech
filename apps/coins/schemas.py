import uuid
from datetime import datetime

from pydantic import Field, field_validator

from apps.schemas import Input, Output, Reference, partial
from apps.types import CoinKind, OrderStatus

MOST = 1000  # at once: a mistake must not empty the shop


class GiveInput(Input):
    student_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)
    # Minus takes coins back: only for those who manage students.
    amount: int = Field(ge=-MOST, le=MOST)
    reason: str = Field(min_length=2, max_length=200)

    @field_validator("amount")
    @classmethod
    def _not_zero(cls, amount: int) -> int:
        if amount == 0:
            raise ValueError("Zero coins change nothing")
        return amount


class CoinEntryRead(Output):
    id: uuid.UUID
    kind: CoinKind
    amount: int
    reason: str | None
    created_at: datetime


class StaffCoinEntry(CoinEntryRead):
    created_by: Reference | None


class PrizeInput(Input):
    name: str = Field(min_length=2, max_length=100)
    price: int = Field(gt=0, le=1_000_000)
    stock: int | None = Field(default=None, ge=0, le=1_000_000)
    is_active: bool = True


PrizeUpdate = partial("PrizeUpdate", PrizeInput)


class PrizeRead(Output):
    id: uuid.UUID
    name: str
    price: int
    stock: int | None
    is_active: bool
    picture_url: str | None


class OrderInput(Input):
    prize_id: uuid.UUID


class DeskOrderInput(OrderInput):
    student_id: uuid.UUID


class OrderRead(Output):
    id: uuid.UUID
    prize_id: uuid.UUID
    name: str
    price: int
    status: OrderStatus
    created_at: datetime
    closed_at: datetime | None


class DeskOrderRead(OrderRead):
    student: Reference


class CoinsRead(Output):
    balance: int
    entries: list[StaffCoinEntry]  # the newest first
    orders: list[OrderRead]


class RatingRow(Output):
    student: Reference
    earned: int  # this month
    balance: int


class FamilyCoins(Output):
    balance: int
    prizes: list[PrizeRead]
    orders: list[OrderRead]
    entries: list[CoinEntryRead]
