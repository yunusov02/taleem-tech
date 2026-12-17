import uuid

from sqlmodel import func, select

from apps import clock
from apps.auth.permissions import Permission
from apps.auth.tenancy import Tenant
from apps.branch.models import Branch
from apps.centre.service import get_settings
from apps.crud import save
from apps.errors import ApiError, ErrorCode
from apps.finance.models import (
    CashEntry,
    CashShift,
    ExpenseTemplate,
)
from apps.finance.schemas import (
    EXPENSES,
    CashEntryInput,
    CloseShiftInput,
    OpenShiftInput,
)
from apps.types import PaymentMethod

# --- cash shifts ----------------------------------------------------------


async def open_shift(tenant: Tenant, data: OpenShiftInput) -> CashShift:
    await tenant.check((Branch, data.branch_id))
    already = select(CashShift.id).where(
        CashShift.branch_id == data.branch_id,
        CashShift.cashier_id == tenant.id,
        CashShift.closed_at.is_(None),
    )
    if (await tenant.session.exec(already)).first():
        raise ApiError(ErrorCode.SHIFT_OPEN)
    shift = CashShift(**data.model_dump(), cashier_id=tenant.id)
    await save(tenant.session, shift)
    return shift


async def get_shift(
    tenant: Tenant, branch_id: uuid.UUID, method: PaymentMethod
) -> CashShift | None:
    """The open shift of this person. Locked, so that it is not closed meanwhile."""
    statement = (
        select(CashShift)
        .where(
            CashShift.branch_id == branch_id,
            CashShift.cashier_id == tenant.id,
            CashShift.closed_at.is_(None),
        )
        .with_for_update(read=True)
        .execution_options(populate_existing=True)
    )
    shift = (await tenant.session.exec(statement)).first()
    if shift is None and method is PaymentMethod.CASH:
        if (await get_settings(tenant.session)).require_cash_shift:
            raise ApiError(ErrorCode.SHIFT_REQUIRED)
    return shift


async def close_shift(
    tenant: Tenant, shift_id: uuid.UUID, data: CloseShiftInput
) -> None:
    shift = await tenant.get(CashShift, shift_id, lock=True)
    if shift.cashier_id != tenant.id:
        tenant.require(Permission.FINANCE_MANAGE)
    if shift.closed_at is not None:
        raise ApiError(ErrorCode.SHIFT_CLOSED)

    cash = select(func.coalesce(func.sum(CashEntry.amount), 0)).where(
        CashEntry.shift_id == shift.id, CashEntry.method == PaymentMethod.CASH
    )
    shift.expected_cash = shift.opening_cash + (await tenant.session.exec(cash)).one()
    shift.counted_cash = data.counted_cash
    shift.note = data.note
    shift.closed_at = clock.now()
    await save(tenant.session, shift)


# --- cash book ------------------------------------------------------------


async def create_entry(tenant: Tenant, data: CashEntryInput) -> CashEntry:
    await tenant.check(
        (Branch, data.branch_id), (ExpenseTemplate, data.expense_template_id)
    )
    shift = await get_shift(tenant, data.branch_id, data.method)
    entry = CashEntry(
        **data.model_dump(exclude={"amount"}),
        amount=-data.amount if data.category in EXPENSES else data.amount,
        shift_id=shift.id if shift else None,
        created_by_id=tenant.id,
    )
    await save(tenant.session, entry)
    return entry


async def reverse_cash_entry(
    tenant: Tenant, entry: CashEntry, reason: str
) -> CashEntry:
    """The caller commits."""
    session = tenant.session
    if entry.reverses_id is not None:
        raise ApiError(ErrorCode.ENTRY_REVERSED)
    reversed_by = select(CashEntry.id).where(CashEntry.reverses_id == entry.id)
    if (await session.exec(reversed_by)).first():
        raise ApiError(ErrorCode.ENTRY_REVERSED)
    if entry.shift_id is not None:
        closed_at = (
            select(CashShift.closed_at)
            .where(CashShift.id == entry.shift_id)
            .with_for_update(read=True)
        )
        if (await session.exec(closed_at)).one() is not None:
            raise ApiError(ErrorCode.SHIFT_CLOSED)

    copied = entry.model_dump(
        include={
            "branch_id",
            "shift_id",
            "method",
            "category",
            "payment_id",
            "payroll_id",
            "expense_template_id",
        }
    )
    correction = CashEntry(
        **copied,
        amount=-entry.amount,
        description=reason,
        reverses_id=entry.id,
        created_by_id=tenant.id,
    )
    session.add(correction)
    return correction


async def reverse_by_hand(tenant: Tenant, entry: CashEntry, reason: str) -> CashEntry:
    if entry.payment_id is not None or entry.payroll_id is not None:
        raise ApiError(ErrorCode.ENTRY_AUTOMATIC)
    correction = await reverse_cash_entry(tenant, entry, reason)
    await save(tenant.session)
    return correction
