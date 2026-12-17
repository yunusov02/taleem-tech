import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, status
from sqlalchemy.orm import joinedload
from sqlmodel import select

from apps import clock
from apps.auth.permissions import Permission
from apps.auth.tenancy import Tenant, TenantDependency, can, owned
from apps.crud import PageParameters, paginate
from apps.documents.paper import FILE, answer
from apps.documents.receipt import get_receipt, number_of
from apps.documents.words import Language
from apps.payments import service
from apps.payments.billing import get_balance
from apps.payments.models import LedgerEntry, Payment
from apps.payments.schemas import (
    CancelPaymentInput,
    PaymentInput,
    PaymentRead,
    RefundInput,
    Statement,
)
from apps.schemas import Page
from apps.student.models import Student
from apps.types import PaymentKind, PaymentMethod, PaymentStatus

payments = APIRouter()
ledger = APIRouter()

READ = can(Permission.PAYMENTS_READ)
CREATE = can(Permission.PAYMENTS_CREATE)
CANCEL = can(Permission.PAYMENTS_CANCEL)
OwnedPayment = Annotated[Payment, owned(Payment, "payment_id", *service.WITH_DETAILS)]


async def _detail(tenant: Tenant, payment_id: uuid.UUID) -> Payment:
    return await tenant.get(Payment, payment_id, *service.WITH_DETAILS, fresh=True)


async def get_statement(
    tenant: Tenant, student: Student, page: PageParameters
) -> Statement:
    # Not limited to the branches of the person asking: the rows must add up to the
    # balance, also when the student goes to a group in another branch.
    statement = (
        select(LedgerEntry)
        .where(LedgerEntry.student_id == student.id)
        .options(joinedload(LedgerEntry.referral))
    )
    result = await paginate(
        tenant.session, statement, page, LedgerEntry.created_at.desc(), LedgerEntry.id
    )
    return Statement.model_validate(
        {**result, "balance": await get_balance(tenant.session, student.id)}
    )


@payments.get("", response_model=Page[PaymentRead], dependencies=[READ])
async def list_payments(
    tenant: TenantDependency,
    page: PageParameters,
    student_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    shift_id: uuid.UUID | None = None,
    kind: PaymentKind | None = None,
    method: PaymentMethod | None = None,
    status: PaymentStatus | None = None,
    day_from: date | None = None,
    day_to: date | None = None,
):
    statement = tenant.select(Payment).options(*service.WITH_DETAILS)
    for column, value in (
        (Payment.student_id, student_id),
        (Payment.branch_id, branch_id),
        (Payment.shift_id, shift_id),
        (Payment.kind, kind),
        (Payment.method, method),
        (Payment.status, status),
    ):
        if value is not None:
            statement = statement.where(column == value)
    if day_from is not None:
        statement = statement.where(Payment.paid_at >= clock.at(day_from))
    if day_to is not None:
        statement = statement.where(Payment.paid_at < clock.at(day_to + clock.DAY))
    return await paginate(
        tenant.session, statement, page, Payment.paid_at.desc(), Payment.id
    )


@payments.get("/{payment_id}", response_model=PaymentRead, dependencies=[READ])
async def get_payment(payment: OwnedPayment):
    return payment


@payments.get("/{payment_id}/receipt", dependencies=[READ], **FILE)
async def get_payment_receipt(
    payment: OwnedPayment, tenant: TenantDependency, language: Language = "uz"
):
    """A PDF for the printer of a cash desk."""
    paper = await get_receipt(tenant, payment, language)
    return answer(paper, f"chek-{number_of(payment.id)}")


@payments.post(
    "",
    response_model=PaymentRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[CREATE],
)
async def take_payment(data: PaymentInput, tenant: TenantDependency):
    payment = await service.record(
        tenant, PaymentKind.PAYMENT, data, prepaid_rule_id=data.prepaid_rule_id
    )
    return await _detail(tenant, payment.id)


@payments.post(
    "/refund",
    response_model=PaymentRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[CANCEL],
)
async def give_refund(data: RefundInput, tenant: TenantDependency):
    payment = await service.give_back(tenant, data)
    return await _detail(tenant, payment.id)


@payments.post(
    "/{payment_id}/cancel", response_model=PaymentRead, dependencies=[CANCEL]
)
async def cancel_payment(
    payment: OwnedPayment, data: CancelPaymentInput, tenant: TenantDependency
):
    """Payments are never deleted or edited: cancel it and record a new one."""
    await service.cancel(tenant, payment.id, data.reason)
    return await _detail(tenant, payment.id)


@ledger.post(
    "/{entry_id}/reverse",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[can(Permission.PRICES_MANAGE)],
)
async def reverse_correction(
    entry: Annotated[LedgerEntry, owned(LedgerEntry, "entry_id")],
    data: CancelPaymentInput,
    tenant: TenantDependency,
) -> None:
    await service.reverse_correction(tenant, entry, data.reason)
