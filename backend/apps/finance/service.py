import uuid
from datetime import date
from typing import Any

from sqlalchemy import ColumnElement, Date, cast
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
    INCOME,
    CashEntryInput,
    CloseShiftInput,
    ExpenseTemplateRead,
    OpenShiftInput,
    TransferInput,
)
from apps.types import CashCategory, ExpenseFrequency, PaymentMethod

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
    is_out = data.category in EXPENSES or data.category is CashCategory.OWNER_OUT
    entry = CashEntry(
        **data.model_dump(exclude={"amount"}),
        amount=-data.amount if is_out else data.amount,
        shift_id=shift.id if shift else None,
        created_by_id=tenant.id,
    )
    await save(tenant.session, entry)
    return entry


async def get_summary(
    tenant: Tenant, filters: list[ColumnElement[bool]], branch_id: uuid.UUID | None
) -> dict[str, Any]:
    is_income = CashEntry.category.in_((*INCOME, CashCategory.OWNER_IN))
    amount = func.sum(CashEntry.amount)
    totals = (
        select(
            func.coalesce(amount.filter(is_income), 0),
            func.coalesce(-amount.filter(~is_income), 0),
        )
        .where(CashEntry.category != CashCategory.TRANSFER, *filters)
        .where(*tenant.visible(CashEntry))
    )
    income, expense = (await tenant.session.exec(totals)).one()
    now = (
        select(CashEntry.branch_id, CashEntry.method, amount)
        .where(*tenant.visible(CashEntry))
        .group_by(CashEntry.branch_id, CashEntry.method)
        .having(amount != 0)
        .order_by(amount.desc())
    )
    if branch_id is not None:
        now = now.where(CashEntry.branch_id == branch_id)
    balances = [
        {"branch_id": branch, "method": method, "amount": left}
        for branch, method, left in await tenant.session.exec(now)
    ]
    return {"income": income, "expense": expense, "balances": balances}


async def transfer(tenant: Tenant, data: TransferInput) -> None:
    """Two entries whose sum is zero."""
    for place, amount in ((data.source, -data.amount), (data.target, data.amount)):
        await tenant.check((Branch, place.branch_id))
        shift = await get_shift(tenant, place.branch_id, place.method)
        tenant.session.add(
            CashEntry(
                branch_id=place.branch_id,
                method=place.method,
                amount=amount,
                category=CashCategory.TRANSFER,
                shift_id=shift.id if shift else None,
                description=data.description,
                created_by_id=tenant.id,
            )
        )
    await save(tenant.session)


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
        # It must disappear from the month it was counted in.
        period=entry.period or clock.month_of(clock.local_date(entry.occurred_at)),
        reverses_id=entry.id,
        created_by_id=tenant.id,
    )
    session.add(correction)
    return correction


async def reverse_by_hand(tenant: Tenant, entry: CashEntry, reason: str) -> CashEntry:
    if (
        entry.payment_id is not None
        or entry.payroll_id is not None
        or entry.category is CashCategory.TRANSFER
    ):
        raise ApiError(ErrorCode.ENTRY_AUTOMATIC)
    correction = await reverse_cash_entry(tenant, entry, reason)
    await save(tenant.session)
    return correction


# --- repeating expenses ---------------------------------------------------


def _period_start(frequency: ExpenseFrequency, today: date) -> date:
    if frequency is ExpenseFrequency.DAILY:
        return today
    if frequency is ExpenseFrequency.WEEKLY:
        return today - clock.DAY * today.weekday()
    if frequency is ExpenseFrequency.MONTHLY:
        return clock.month_of(today)
    if frequency is ExpenseFrequency.QUARTERLY:
        return today.replace(month=(today.month - 1) // 3 * 3 + 1, day=1)
    return today.replace(month=1, day=1)


async def read_templates(
    tenant: Tenant, templates: list[ExpenseTemplate]
) -> list[ExpenseTemplateRead]:
    """With when each of them was paid, and whether it is time to pay again."""
    reversed_ones = select(CashEntry.reverses_id).where(
        CashEntry.reverses_id.is_not(None)
    )
    # Rent for December that was paid in November is paid for December.
    paid_day = cast(func.timezone(clock.TIMEZONE.key, CashEntry.occurred_at), Date)
    statement = (
        select(
            CashEntry.expense_template_id,
            func.max(CashEntry.occurred_at),
            func.max(func.coalesce(CashEntry.period, paid_day)),
        )
        .where(
            CashEntry.expense_template_id.in_([template.id for template in templates]),
            CashEntry.reverses_id.is_(None),
            CashEntry.id.not_in(reversed_ones),
        )
        .group_by(CashEntry.expense_template_id)
    )
    paid = {
        template_id: (clock.local_date(paid_at), paid_for)
        for template_id, paid_at, paid_for in await tenant.session.exec(statement)
    }
    rows = []
    for template in templates:
        row = ExpenseTemplateRead.model_validate(template)
        paid_on, paid_for = paid.get(template.id, (None, None))
        row.paid_on = paid_on
        if template.frequency in (ExpenseFrequency.DAILY, ExpenseFrequency.WEEKLY):
            paid_for = paid_on  # a month says nothing about the week
        start = _period_start(template.frequency, clock.today())
        row.is_due = template.is_active and (paid_for or date.min) < start
        rows.append(row)
    return rows
