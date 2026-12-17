import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, Index, LargeBinary
from sqlmodel import Field

from apps.auth.models import Membership
from apps.db.basemodel import (
    TIMESTAMP,
    CentreOwned,
    SoftDelete,
    Table,
    choice,
    reference,
    related,
)
from apps.student.models import Student
from apps.types import CoinKind, OrderStatus


class CoinEntry(Table, CentreOwned, table=True):
    """Coins of a student, kept as money is: the balance is the sum of the rows.

    Rows are never changed or deleted (the database rejects it).
    """

    __tablename__ = "coin_entry"
    __table_args__ = (
        Index("ix_coin_entry_balance", "student_id", postgresql_include=["amount"]),
        CheckConstraint("amount <> 0", name="amount"),
    )

    student_id: uuid.UUID = reference("student.id", index=False)
    kind: CoinKind = Field(sa_type=choice(CoinKind), nullable=False)
    amount: int = Field(nullable=False)
    reason: str | None = Field(default=None, max_length=200)
    lesson_id: uuid.UUID | None = reference("lesson.id", optional=True)
    order_id: uuid.UUID | None = reference("prize_order.id", optional=True)
    created_by_id: uuid.UUID | None = reference("membership.id", optional=True)

    created_by: Membership | None = related()


class Prize(Table, CentreOwned, SoftDelete, table=True):
    __table_args__ = (
        CheckConstraint("price > 0", name="price"),
        CheckConstraint("stock >= 0", name="stock"),
    )

    name: str = Field(max_length=100, nullable=False)
    price: int = Field(nullable=False)  # coins
    stock: int | None = Field(default=None)  # empty: there are always enough
    is_active: bool = Field(default=True, nullable=False)
    picture_id: uuid.UUID | None = Field(default=None)  # a row of prize_picture

    @property
    def picture_url(self) -> str | None:
        if self.picture_id is None:
            return None
        return f"/api/v1/prize-pictures/{self.picture_id}"


class PrizePicture(Table, CentreOwned, table=True):
    __tablename__ = "prize_picture"
    __table_args__ = (Index("uq_prize_picture_prize", "prize_id", unique=True),)

    prize_id: uuid.UUID = reference("prize.id", index=False)
    media_type: str = Field(max_length=20, nullable=False)
    content: bytes = Field(sa_type=LargeBinary, nullable=False)


class PrizeOrder(Table, CentreOwned, table=True):
    """The coins are taken at once, and come back if the order is cancelled."""

    __tablename__ = "prize_order"
    __table_args__ = (
        Index("ix_prize_order_list", "centre_id", "status", "created_at"),
    )

    student_id: uuid.UUID = reference("student.id")
    prize_id: uuid.UUID = reference("prize.id")
    name: str = Field(max_length=100, nullable=False)  # both as they were then
    price: int = Field(nullable=False)
    status: OrderStatus = Field(
        default=OrderStatus.NEW, sa_type=choice(OrderStatus), nullable=False
    )
    closed_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)
    closed_by_id: uuid.UUID | None = reference("membership.id", optional=True)

    student: Student = related()
