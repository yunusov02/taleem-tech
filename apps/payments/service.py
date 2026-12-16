import uuid

from sqlalchemy.orm import joinedload
from sqlmodel import select

from apps import clock
from apps.auth.models import Membership
from apps.auth.tenancy import Tenant
from apps.branch.models import Branch
from apps.crud import save
from apps.errors import conflict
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


async def record(tenant: Tenant, kind: PaymentKind, data: PaymentInput) -> Payment:
    """A payment or a refund: the document, the student's account and the cash book."""
    session = tenant.session
    is_refund = kind is PaymentKind.REFUND
    # The lock keeps two refunds from spending the same balance.
    student = await tenant.get(Student, data.student_id, lock=is_refund)
    if is_refund and data.amount > await get_balance(session, student.id):
        raise conflict("The refund is more than the student's balance")

    branch = await tenant.get(Branch, data.branch_id or student.branch_id)
    shift = await get_shift(tenant, branch.id, data.method)
    payment = Payment(
        student_id=student.id,
        branch_id=branch.id,
        kind=kind,
        amount=data.amount,
        method=data.method,
        comment=data.comment,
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
        ),
        CashEntry(
            **common,
            shift_id=payment.shift_id,
            method=data.method,
            category=CashCategory.STUDENT_PAYMENT,
            occurred_at=payment.paid_at,
        ),
    )
    return payment


async def cancel(tenant: Tenant, payment_id: uuid.UUID, reason: str) -> None:
    """Undo a mistake of the same day. Later the money is given back by a refund."""
    session = tenant.session
    payment = await tenant.get(Payment, payment_id, lock=True)
    if payment.status is PaymentStatus.CANCELLED:
        raise conflict("The payment has already been cancelled")
    if clock.local_date(payment.paid_at) != clock.today():
        raise conflict("Only today's payments can be cancelled: make a refund")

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


async def correct(tenant: Tenant, student: Student, data: CorrectionInput) -> None:
    await save(
        tenant.session,
        LedgerEntry(
            **data.model_dump(),
            student_id=student.id,
            branch_id=student.branch_id,
            created_by_id=tenant.id,
        ),
    )


async def reverse_correction(tenant: Tenant, entry: LedgerEntry, reason: str) -> None:
    if entry.kind not in MANUAL or entry.reverses_id is not None:
        raise conflict("Only a bonus or an adjustment can be reversed by hand")
    reversed_by = select(LedgerEntry.id).where(LedgerEntry.reverses_id == entry.id)
    if (await tenant.session.exec(reversed_by)).first():
        raise conflict("The entry has already been reversed")
    await _reverse(tenant, entry, reason)
    await save(tenant.session)
