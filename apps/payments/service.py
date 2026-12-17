import uuid
from datetime import date, time

from sqlalchemy.orm import joinedload
from sqlmodel import select

from apps import clock
from apps.auth.models import Membership
from apps.auth.tenancy import Tenant
from apps.branch.models import Branch
from apps.crud import save
from apps.errors import ApiError, ErrorCode
from apps.finance.models import CashEntry
from apps.finance.service import get_shift, reverse_cash_entry
from apps.payments.billing import get_balance
from apps.payments.models import LedgerEntry, Payment
from apps.payments.schemas import CorrectionInput, PaymentInput
from apps.student.models import Student
from apps.types import CashCategory, LedgerKind, PaymentKind, PaymentStatus

WITH_DETAILS = (
    joinedload(Payment.student),
    joinedload(Payment.created_by).joinedload(Membership.user),
)
MANUAL = (LedgerKind.BONUS, LedgerKind.ADJUSTMENT)
NOON = time(12)  # of a day whose exact time nobody wrote down


async def record(
    tenant: Tenant,
    kind: PaymentKind,
    data: PaymentInput,
    *,
    paid_on: date | None = None,
    commit: bool = True,
) -> Payment:
    """A payment or a refund: the document, the student's account and the cash book.

    `paid_on` is for money that was taken before the centre began to work here. It has
    been counted long ago, so it belongs to no cash shift.
    """
    session = tenant.session
    is_refund = kind is PaymentKind.REFUND
    # The lock keeps two refunds from spending the same balance.
    student = await tenant.get(Student, data.student_id, lock=is_refund)
    if is_refund and data.amount > await get_balance(session, student.id):
        raise ApiError(ErrorCode.REFUND_TOO_LARGE)

    branch = await tenant.get(Branch, data.branch_id or student.branch_id)
    shift = None
    if paid_on is None:
        shift = await get_shift(tenant, branch.id, data.method)
    payment = Payment(
        student_id=student.id,
        branch_id=branch.id,
        kind=kind,
        amount=data.amount,
        method=data.method,
        comment=data.comment,
        paid_at=clock.now() if paid_on is None else clock.at(paid_on, NOON),
        shift_id=shift.id if shift else None,
        created_by_id=tenant.id,
    )
    await save(session, payment, commit=False)

    common = {
        "branch_id": branch.id,
        "amount": -data.amount if is_refund else data.amount,
        "payment_id": payment.id,
        "created_by_id": tenant.id,
        "description": data.comment,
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
            shift_id=payment.shift_id,
            method=data.method,
            category=CashCategory.STUDENT_PAYMENT,
            occurred_at=payment.paid_at,
        ),
        commit=commit,
    )
    return payment


async def cancel(tenant: Tenant, payment_id: uuid.UUID, reason: str) -> None:
    """Undo a mistake of the same day. Later the money is given back by a refund."""
    session = tenant.session
    payment = await tenant.get(Payment, payment_id, lock=True)
    if payment.status is PaymentStatus.CANCELLED:
        raise ApiError(ErrorCode.PAYMENT_CANCELLED)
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
        commit=commit,
    )


async def reverse_correction(tenant: Tenant, entry: LedgerEntry, reason: str) -> None:
    if entry.kind not in MANUAL or entry.reverses_id is not None:
        raise ApiError(ErrorCode.ENTRY_AUTOMATIC)
    reversed_by = select(LedgerEntry.id).where(LedgerEntry.reverses_id == entry.id)
    if (await tenant.session.exec(reversed_by)).first():
        raise ApiError(ErrorCode.ENTRY_REVERSED)
    await _reverse(tenant, entry, reason)
    await save(tenant.session)
