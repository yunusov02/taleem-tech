import uuid
from base64 import b64encode
from collections.abc import Iterable
from datetime import date
from decimal import Decimal
from typing import Any
from urllib.parse import urlencode

from sqlalchemy.orm import joinedload
from sqlmodel import func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.auth.tenancy import Tenant
from apps.crud import apply, save
from apps.errors import ApiError, ErrorCode
from apps.imports.workbook import open_workbook
from apps.online import payme
from apps.online.gateway import to_tiyin
from apps.online.models import OnlinePayment, PaymentProvider
from apps.online.schemas import (
    Comparison,
    OnlineDay,
    OnlinePaymentRead,
    PayLink,
    ProviderInput,
    ProviderRead,
    ProviderUpdate,
)
from apps.settings import settings
from apps.student.models import Student
from apps.types import OnlineProvider, OnlineState

NEEDED = {
    OnlineProvider.PAYME: ("merchant_id",),
    OnlineProvider.CLICK: ("merchant_id", "service_id"),
    OnlineProvider.UZUM: ("service_id", "login"),
}
WITH_DETAILS = (
    joinedload(OnlinePayment.provider),
    joinedload(OnlinePayment.student),
)
MOST_ROWS = 20_000  # of the file of a payment system


# --- contracts ------------------------------------------------------------


def describe(provider: PaymentProvider) -> ProviderRead:
    url = f"{settings.PUBLIC_URL}/api/v1/online/{provider.kind.value}/{provider.id}"
    return ProviderRead.model_validate({**provider.model_dump(), "callback_url": url})


def _check(provider: PaymentProvider) -> None:
    if not all(getattr(provider, name) for name in NEEDED[provider.kind]):
        raise ApiError(ErrorCode.PROVIDER_INCOMPLETE)
    if provider.ikpu and not provider.package_code:
        raise ApiError(ErrorCode.PROVIDER_INCOMPLETE)


async def connect(tenant: Tenant, data: ProviderInput) -> PaymentProvider:
    provider = PaymentProvider(**data.model_dump())
    _check(provider)
    await save(tenant.session, provider)
    return provider


async def change(
    tenant: Tenant, provider: PaymentProvider, data: ProviderUpdate
) -> None:
    apply(provider, data)
    _check(provider)
    await save(tenant.session, provider)


# --- payments -------------------------------------------------------------


def receipt_url(payment: OnlinePayment | None) -> str | None:
    """The fiscal receipt. It came from outside, and it will become a link."""
    receipt = (payment and payment.receipts.get("PERFORM")) or {}
    url = str(receipt.get("qr_code_url", ""))
    return url if url.startswith("https://") else None


def read(payment: OnlinePayment) -> OnlinePaymentRead:
    return OnlinePaymentRead.model_validate(
        {
            **payment.model_dump(),
            "provider": payment.provider.kind,
            "student": payment.student,
            "receipt_url": receipt_url(payment),
        }
    )


def in_days(column: Any, day_from: date | None, day_to: date | None) -> list[Any]:
    rules = []
    if day_from is not None:
        rules.append(column >= clock.at(day_from))
    if day_to is not None:
        rules.append(column < clock.at(day_to + clock.DAY))
    return rules


async def by_day(tenant: Tenant, day_from: date, day_to: date) -> list[OnlineDay]:
    rows: dict[tuple[date, OnlineProvider], OnlineDay] = {}
    for moment, name, states in (
        (OnlinePayment.paid_at, "paid", (OnlineState.PAID, OnlineState.REFUNDED)),
        (OnlinePayment.cancelled_at, "refunded", (OnlineState.REFUNDED,)),
    ):
        day = func.date(func.timezone(clock.TIMEZONE.key, moment)).label("day")
        statement = (
            select(
                day,
                PaymentProvider.kind,
                func.count(),
                func.sum(OnlinePayment.amount),
            )
            .join(PaymentProvider, PaymentProvider.id == OnlinePayment.provider_id)
            .where(
                OnlinePayment.state.in_(states),
                *tenant.visible(OnlinePayment),
                *in_days(moment, day_from, day_to),
            )
            .group_by(day, PaymentProvider.kind)
        )
        for on, kind, count, amount in await tenant.session.exec(statement):
            empty = OnlineDay(
                day=on, provider=kind, count=0, paid=Decimal(0), refunded=Decimal(0)
            )
            row = rows.setdefault((on, kind), empty)
            setattr(row, name, amount)
            if name == "paid":
                row.count = count
    return sorted(rows.values(), key=lambda row: (row.day, row.provider), reverse=True)


def _read_columns(content: bytes) -> list[set[str]]:
    """The words of every column, whatever the columns are called."""
    workbook = open_workbook(content)
    columns: list[set[str]] = []
    for worksheet in workbook.worksheets:
        found: dict[int, set[str]] = {}
        for row in worksheet.iter_rows(max_row=MOST_ROWS, max_col=60, values_only=True):
            for index, value in enumerate(row):
                if value is not None:
                    if isinstance(value, float) and value.is_integer():
                        value = int(value)  # a long number in Excel
                    found.setdefault(index, set()).add(str(value).strip())
        columns.extend(found.values())
    workbook.close()
    return columns


def _alike(word: str, known: Iterable[str]) -> bool:
    """A title or a total in the same column is not the number of a payment."""
    sizes = {len(name) for name in known}
    if all(name.isdigit() for name in known):  # a counter, it may get longer
        return word.isdigit() and min(sizes) - 1 <= len(word) <= max(sizes) + 1
    has_digit = any(letter.isdigit() for letter in word)
    return has_digit and " " not in word and len(word) in sizes


async def compare(
    tenant: Tenant,
    provider: PaymentProvider,
    day_from: date,
    day_to: date,
    content: bytes,
) -> Comparison:
    """Every payment system draws its list in its own way.

    So the column with the numbers of payments is the one where most of ours are.
    """
    session = tenant.session
    columns = _read_columns(content)
    words = set().union(*columns)
    ours = (
        select(OnlinePayment)
        .where(OnlinePayment.provider_id == provider.id)
        .options(*WITH_DETAILS)
        .order_by(OnlinePayment.created_at)
    )
    in_file = (
        await session.exec(ours.where(OnlinePayment.external_id.in_(words)))
    ).all()
    if not in_file:
        raise ApiError(ErrorCode.REGISTRY_UNKNOWN)
    names = {payment.external_id for payment in in_file}
    column = max(columns, key=lambda words: len(words & names))
    paid = await session.exec(
        ours.where(
            OnlinePayment.state == OnlineState.PAID,
            *in_days(OnlinePayment.paid_at, day_from, day_to),
        )
    )
    done = (OnlineState.PAID, OnlineState.REFUNDED)
    return Comparison(
        matched=sum(payment.state in done for payment in in_file),
        only_here=[read(p) for p in paid.all() if p.external_id not in names],
        not_paid_here=[read(p) for p in in_file if p.state not in done],
        only_there=sorted(w for w in column - names if _alike(w, names)),
    )


# --- for students and parents ---------------------------------------------


async def pay_links(
    session: AsyncSession, student: Student, amount: Decimal, language: str
) -> list[PayLink]:
    """The session is bound to the centre of the student."""
    statement = select(PaymentProvider).where(PaymentProvider.is_active)
    statement = statement.order_by(PaymentProvider.kind)
    back = f"{settings.PUBLIC_URL}/family"
    links = []
    for provider in (await session.exec(statement)).all():
        url = None
        if provider.kind is OnlineProvider.PAYME:
            account = f"ac.{payme.ACCOUNT}={student.code}"
            words = (
                f"m={provider.merchant_id};{account};a={to_tiyin(amount)};"
                f"l={language};c={back}"
            )
            url = f"https://checkout.paycom.uz/{b64encode(words.encode()).decode()}"
        elif provider.kind is OnlineProvider.CLICK:
            query = {
                "service_id": provider.service_id,
                "merchant_id": provider.merchant_id,
                "amount": f"{amount:.2f}",
                "transaction_param": student.code,
                "return_url": back,
            }
            url = f"https://my.click.uz/services/pay?{urlencode(query)}"
        links.append(PayLink(provider=provider.kind, url=url))
    return links


async def get_provider(
    session: AsyncSession, kind: OnlineProvider, provider_id: uuid.UUID
) -> PaymentProvider | None:
    """The session is not bound to a centre yet: the address says which one it is."""
    statement = select(PaymentProvider).where(
        PaymentProvider.id == provider_id, PaymentProvider.kind == kind
    )
    return (await session.exec(statement)).first()
