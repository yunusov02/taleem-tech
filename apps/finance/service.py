import uuid

from sqlalchemy.orm import joinedload, selectinload
from sqlmodel import func, select

from apps import clock
from apps.auth.models import Membership
from apps.auth.permissions import Permission
from apps.auth.tenancy import Tenant
from apps.branch.models import Branch
from apps.centre.service import get_settings
from apps.crud import save
from apps.errors import conflict
from apps.finance.models import (
    CashEntry,
    CashShift,
    ExpenseTemplate,
    Payroll,
    PayrollLine,
)
from apps.finance.schemas import (
    EXPENSES,
    CashEntryInput,
    CloseShiftInput,
    OpenShiftInput,
    PayInput,
    PayrollInput,
    PayrollLineInput,
)
from apps.group.models import Group
from apps.types import CashCategory, PaymentMethod, PayrollStatus

# --- cash shifts ----------------------------------------------------------


async def open_shift(tenant: Tenant, data: OpenShiftInput) -> CashShift:
    await tenant.check((Branch, data.branch_id))
    already = select(CashShift.id).where(
        CashShift.branch_id == data.branch_id,
        CashShift.cashier_id == tenant.id,
        CashShift.closed_at.is_(None),
    )
    if (await tenant.session.exec(already)).first():
        raise conflict("Your cash shift in this branch is already open")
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
            raise conflict("Open a cash shift first")
    return shift


async def close_shift(
    tenant: Tenant, shift_id: uuid.UUID, data: CloseShiftInput
) -> None:
    shift = await tenant.get(CashShift, shift_id, lock=True)
    if shift.cashier_id != tenant.id:
        tenant.require(Permission.FINANCE_MANAGE)
    if shift.closed_at is not None:
        raise conflict("The shift has already been closed")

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
        raise conflict("This entry is a correction itself")
    reversed_by = select(CashEntry.id).where(CashEntry.reverses_id == entry.id)
    if (await session.exec(reversed_by)).first():
        raise conflict("The entry has already been reversed")
    if entry.shift_id is not None:
        closed_at = (
            select(CashShift.closed_at)
            .where(CashShift.id == entry.shift_id)
            .with_for_update(read=True)
        )
        if (await session.exec(closed_at)).one() is not None:
            raise conflict("The cash shift of this entry has already been closed")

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
        raise conflict("This entry belongs to a payment or a payroll")
    correction = await reverse_cash_entry(tenant, entry, reason)
    await save(tenant.session)
    return correction


# --- payroll --------------------------------------------------------------

WITH_LINES = (
    joinedload(Payroll.membership).joinedload(Membership.user),
    selectinload(Payroll.lines),
)


async def _make_lines(
    tenant: Tenant, lines: list[PayrollLineInput]
) -> list[PayrollLine]:
    await tenant.check(*((Group, line.group_id) for line in lines))
    if sum(line.amount for line in lines) <= 0:
        raise conflict("Nothing is left to pay")
    return [PayrollLine(**line.model_dump()) for line in lines]


async def create_payroll(tenant: Tenant, data: PayrollInput) -> Payroll:
    await tenant.check((Membership, data.staff_id))
    payroll = Payroll(membership_id=data.staff_id, period=data.period)
    payroll.lines = await _make_lines(tenant, data.lines)
    await save(tenant.session, payroll)
    return payroll


async def _lock(
    tenant: Tenant, payroll_id: uuid.UUID, status: PayrollStatus
) -> Payroll:
    payroll = await tenant.get(
        Payroll, payroll_id, selectinload(Payroll.lines), lock=True
    )
    if payroll.status is not status:
        raise conflict(f"The payroll is already {payroll.status.value}")
    return payroll


async def replace_lines(
    tenant: Tenant, payroll_id: uuid.UUID, lines: list[PayrollLineInput]
) -> None:
    payroll = await _lock(tenant, payroll_id, PayrollStatus.DRAFT)
    payroll.lines = await _make_lines(tenant, lines)
    await save(tenant.session, payroll)


async def approve(tenant: Tenant, payroll_id: uuid.UUID) -> None:
    payroll = await _lock(tenant, payroll_id, PayrollStatus.DRAFT)
    payroll.status = PayrollStatus.APPROVED
    payroll.approved_by_id = tenant.id
    payroll.approved_at = clock.now()
    await save(tenant.session, payroll)


async def pay(tenant: Tenant, payroll_id: uuid.UUID, data: PayInput) -> None:
    await tenant.check((Branch, data.branch_id))
    payroll = await _lock(tenant, payroll_id, PayrollStatus.APPROVED)
    shift = await get_shift(tenant, data.branch_id, data.method)
    payroll.status = PayrollStatus.PAID
    payroll.paid_at = clock.now()
    entry = CashEntry(
        branch_id=data.branch_id,
        shift_id=shift.id if shift else None,
        amount=-payroll.total,
        method=data.method,
        category=CashCategory.SALARY,
        payroll_id=payroll.id,
        created_by_id=tenant.id,
    )
    await save(tenant.session, payroll, entry)


async def delete_payroll(tenant: Tenant, payroll_id: uuid.UUID) -> None:
    payroll = await _lock(tenant, payroll_id, PayrollStatus.DRAFT)
    payroll.deleted_at = clock.now()
    await save(tenant.session, payroll)
