import uuid
from datetime import date, datetime

from pydantic import Field

from apps.schemas import Input, Money, Output, Reference, partial
from apps.types import OnlineProvider, OnlineState

Code = Field(default=None, min_length=1, max_length=64)


class ProviderInput(Input):
    """What the payment system has given to the centre."""

    kind: OnlineProvider
    secret: str = Field(min_length=4, max_length=200)  # it is never shown again
    is_active: bool = True
    merchant_id: str | None = Code  # Payme: the cash box. Click: the merchant
    service_id: str | None = Code  # Click, Uzum
    login: str | None = Field(default=None, min_length=1, max_length=100)  # Uzum
    ikpu: str | None = Field(default=None, pattern=r"^\d{17}$")
    package_code: str | None = Field(default=None, pattern=r"^\d{1,20}$")
    vat_percent: int = Field(default=0, ge=0, le=100)


ProviderUpdate = partial("ProviderUpdate", ProviderInput, exclude={"kind"})


class ProviderRead(Output):
    id: uuid.UUID
    kind: OnlineProvider
    is_active: bool
    merchant_id: str | None
    service_id: str | None
    login: str | None
    ikpu: str | None
    package_code: str | None
    vat_percent: int
    callback_url: str  # has to be entered in the cabinet of the payment system


class ProviderName(Output):
    """For those who count the money but do not see the contract."""

    id: uuid.UUID
    kind: OnlineProvider


class OnlineStudent(Reference):
    code: str


class OnlinePaymentRead(Output):
    id: uuid.UUID
    provider: OnlineProvider
    external_id: str
    student: OnlineStudent
    amount: Money
    state: OnlineState
    created_at: datetime
    paid_at: datetime | None
    cancelled_at: datetime | None
    receipt_url: str | None  # the fiscal receipt, if the payment system has sent it


class OnlineDay(Output):
    """What has to be equal to the numbers in the cabinet of the payment system."""

    day: date
    provider: OnlineProvider
    count: int
    paid: Money
    refunded: Money


class Comparison(Output):
    """Their list of payments next to ours."""

    matched: int
    only_here: list[OnlinePaymentRead]  # we have it as paid, their list does not
    not_paid_here: list[OnlinePaymentRead]  # they have it, for us it is not finished
    only_there: list[str]  # their numbers that we have never heard of


class PayLink(Output):
    provider: OnlineProvider
    url: str | None  # empty: there is only the code to type in the application
