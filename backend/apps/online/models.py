import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, Column, Identity, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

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
from apps.student.models import Student
from apps.types import OnlineProvider, OnlineState


class PaymentProvider(Table, CentreOwned, SoftDelete, table=True):
    """The centre's own contract with Payme, Click or Uzum.

    The money goes straight to the account of the centre. We only hear about it. The
    id is a part of the address that they call.
    """

    __tablename__ = "payment_provider"
    __table_args__ = (
        Index("uq_payment_provider_kind", "centre_id", "kind", unique=True),
        CheckConstraint("vat_percent BETWEEN 0 AND 100", name="vat_percent"),
    )

    kind: OnlineProvider = Field(sa_type=choice(OnlineProvider), nullable=False)
    is_active: bool = Field(default=True, nullable=False)
    merchant_id: str | None = Field(default=None, max_length=64)  # Payme, Click
    service_id: str | None = Field(default=None, max_length=64)  # Click, Uzum
    login: str | None = Field(default=None, max_length=100)  # Uzum
    # Whoever has it can say that somebody has paid: never shown, not even to us.
    secret: str = Field(max_length=200, nullable=False)

    # For the fiscal receipt that Payme prints. Without `ikpu` it prints none.
    ikpu: str | None = Field(default=None, max_length=20)
    package_code: str | None = Field(default=None, max_length=20)
    vat_percent: int = Field(default=0, nullable=False)


class OnlinePayment(Table, CentreOwned, table=True):
    """What a payment system says about one payment. `payment_id` is ours, when paid."""

    __tablename__ = "online_payment"
    __table_args__ = (
        Index("uq_online_payment_external", "provider_id", "external_id", unique=True),
        Index("ix_online_payment_list", "centre_id", "created_at"),
        CheckConstraint("amount > 0", name="amount"),
    )

    # Click wants a whole number as our name of the payment.
    number: int | None = Field(
        default=None,
        sa_column=Column(
            BigInteger, Identity(always=True), nullable=False, unique=True
        ),
    )
    provider_id: uuid.UUID = reference("payment_provider.id", index=False)
    student_id: uuid.UUID = reference("student.id")
    external_id: str = Field(max_length=64, nullable=False)
    amount: Decimal = Field(sa_type=MONEY, nullable=False)
    state: OnlineState = Field(
        default=OnlineState.CREATED, sa_type=choice(OnlineState), nullable=False
    )
    external_time: datetime = Field(sa_type=TIMESTAMP, nullable=False)  # their clock
    paid_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)
    cancelled_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)
    cancel_reason: int | None = Field(default=None)  # a code of Payme

    payment_id: uuid.UUID | None = reference("payment.id", optional=True)
    refund_id: uuid.UUID | None = reference("payment.id", optional=True)
    # Fiscal receipts as they came: PERFORM, and CANCEL if the money was given back.
    receipts: dict[str, Any] = Field(
        default_factory=dict, sa_type=JSONB, nullable=False
    )

    provider: PaymentProvider = related()
    student: Student = related()
