import uuid
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import or_
from sqlalchemy.orm import joinedload
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.auth.models import Membership
from apps.auth.tenancy import Tenant
from apps.branch.models import Branch
from apps.crud import save
from apps.enrollment.freezing import thaw
from apps.errors import ApiError, ErrorCode
from apps.finance.models import CashEntry
from apps.finance.service import get_shift, reverse_cash_entry
from apps.online.models import OnlinePayment, PaymentProvider
from apps.payments import prepayment
from apps.payments.billing import get_balance
from apps.payments.models import LedgerEntry, Payment
from apps.payments.schemas import CorrectionInput, MoneyInput, RefundInput
from apps.student.models import Student
from apps.types import (
    CashCategory,
    LedgerKind,
    OnlineProvider,
    PaymentKind,
    PaymentMethod,
    PaymentStatus,
)

WITH_DETAILS = (
    joinedload(Payment.student),
    joinedload(Payment.created_by).joinedload(Membership.user),
)
MANUAL = (LedgerKind.BONUS, LedgerKind.ADJUSTMENT)
NOON = time(12)  # of a day whose exact time nobody wrote down


async def write(
    session: AsyncSession,
    student: Student,
    kind: PaymentKind,
    amount: Decimal,
    method: PaymentMethod,
    *,
    branch_id: uuid.UUID,
    comment: str | None = None,
    paid_at: datetime | None = None,
    shift_id: uuid.UUID | None = None,
    created_by_id: uuid.UUID | None = None,
    commit: bool = True,
) -> Payment:
    """The document, the student's account and the cash book, always together."""
    payment = Payment(
        student_id=student.id,
        branch_id=branch_id,
        kind=kind,
        amount=amount,
        method=method,
        comment=comment,
        paid_at=paid_at or clock.now(),
        shift_id=shift_id,
        created_by_id=created_by_id,
    )
    await save(session, payment, commit=False)
    is_refund = kind is PaymentKind.REFUND
    common = {
        "branch_id": branch_id,
        "amount": -amount if is_refund else amount,
        "payment_id": payment.id,
        "created_by_id": created_by_id,
        "description": comment,
    }
    await save(
        session,
        LedgerEntry(
            **common,
            student_id=student.id,
            kind=LedgerKind.REFUND if is_refund else LedgerKind.PAYMENT,
            occurred_on=clock.local_date(payment.paid_at),
        ),
        CashEntry(
            **common,
            shift_id=shift_id,
            method=method,
            category=CashCategory.STUDENT_PAYMENT,
            occurred_at=payment.paid_at,
        ),
        commit=False,
    )
    if not is_refund:
        await thaw(session, [student.id])
    await save(session, commit=commit)
    return payment


async def _check_method(
    session: AsyncSession, kind: PaymentKind, method: PaymentMethod
) -> None:
    """What a payment system reports by itself must not be written down once more."""
    if method.value not in {provider.value for provider in OnlineProvider}:
        return
    if kind is PaymentKind.REFUND and method is PaymentMethod.CLICK:
        return  # Click does not tell us about money that it gives back
    connected = select(PaymentProvider.id).where(
        PaymentProvider.kind == OnlineProvider(method.value),
        PaymentProvider.is_active,
    )
    if (await session.exec(connected)).first():
        raise ApiError(ErrorCode.PAYMENT_ONLINE)


async def record(
    tenant: Tenant,
    kind: PaymentKind,
    data: MoneyInput,
    *,
    paid_on: date | None = None,
    prepaid_rule_id: uuid.UUID | None = None,
    commit: bool = True,
) -> Payment:
    """A payment or a refund, written down by a person.

    `paid_on` is for money that was taken before the centre began to work here. It has
    been counted long ago, so it belongs to no cash shift. `prepaid_rule_id`: the
    discount for paying ahead that this money gives a right to.
    """
    session = tenant.session
    is_refund = kind is PaymentKind.REFUND
    if paid_on is None:
        await _check_method(session, kind, data.method)
    # The lock keeps two refunds from spending the same balance.
    student = await tenant.get(Student, data.student_id, lock=is_refund)
    if is_refund and data.amount > await get_balance(session, student.id):
        raise ApiError(ErrorCode.REFUND_TOO_LARGE)

    branch = await tenant.get(Branch, data.branch_id or student.branch_id)
    shift = None
    if paid_on is None:
        shift = await get_shift(tenant, branch.id, data.method)
    offer = None
    if prepaid_rule_id is not None:
        offer = await prepayment.prepare(
            tenant, student.id, prepaid_rule_id, data.amount
        )
    payment = await write(
        session,
        student,
        kind,
        data.amount,
        data.method,
        branch_id=branch.id,
        comment=data.comment,
        paid_at=None if paid_on is None else clock.at(paid_on, NOON),
        shift_id=shift.id if shift else None,
        created_by_id=tenant.id,
        commit=False,
    )
    if offer is not None:
        await prepayment.give(tenant, payment, offer)
    await save(session, commit=commit)
    return payment


async def give_back(tenant: Tenant, data: RefundInput) -> Payment:
    if data.ends_prepaid:
        await tenant.check((Student, data.student_id))
        await prepayment.end_prepaid(tenant, data.student_id)
    return await record(tenant, PaymentKind.REFUND, data)


async def cancel(tenant: Tenant, payment_id: uuid.UUID, reason: str) -> None:
    """Undo a mistake of the same day. Later the money is given back by a refund."""
    session = tenant.session
    payment = await tenant.get(Payment, payment_id, lock=True)
    if payment.status is PaymentStatus.CANCELLED:
        raise ApiError(ErrorCode.PAYMENT_CANCELLED)
    online = select(OnlinePayment.id).where(
        or_(
            OnlinePayment.payment_id == payment.id,
            OnlinePayment.refund_id == payment.id,
        )
    )
    if (await session.exec(online)).first():
        raise ApiError(ErrorCode.PAYMENT_ONLINE)
    if clock.local_date(payment.paid_at) != clock.today():
        raise ApiError(ErrorCode.PAYMENT_TOO_OLD)

    payment.status = PaymentStatus.CANCELLED
    payment.cancelled_at = clock.now()
    payment.cancelled_by_id = tenant.id
    payment.cancel_reason = reason

    ledger = select(LedgerEntry).where(LedgerEntry.payment_id == payment.id)
    cash = select(CashEntry).where(CashEntry.payment_id == payment.id)
    await _reverse(tenant, (await session.exec(ledger)).one(), reason)
    await reverse_cash_entry(tenant, (await session.exec(cash)).one(), reason)
    await prepayment.forget_payment(tenant, payment)
    await save(session)


async def _reverse(tenant: Tenant, entry: LedgerEntry, reason: str) -> None:
    copied = {"student_id", "branch_id", "kind", "payment_id"}
    tenant.session.add(
        LedgerEntry(
            **entry.model_dump(include=copied),
            amount=-entry.amount,
            description=reason,
            reverses_id=entry.id,
            created_by_id=tenant.id,
        )
    )


async def correct(
    tenant: Tenant, student: Student, data: CorrectionInput, *, commit: bool = True
) -> None:
    await save(
        tenant.session,
        LedgerEntry(
            **data.model_dump(),
            student_id=student.id,
            branch_id=student.branch_id,
            created_by_id=tenant.id,
        ),
        commit=False,
    )
    await thaw(tenant.session, [student.id])
    await save(tenant.session, commit=commit)


async def reverse_correction(tenant: Tenant, entry: LedgerEntry, reason: str) -> None:
    if entry.kind not in MANUAL or entry.reverses_id is not None:
        raise ApiError(ErrorCode.ENTRY_AUTOMATIC)
    reversed_by = select(LedgerEntry.id).where(LedgerEntry.reverses_id == entry.id)
    if (await tenant.session.exec(reversed_by)).first():
        raise ApiError(ErrorCode.ENTRY_REVERSED)
    await _reverse(tenant, entry, reason)
    await save(tenant.session)
