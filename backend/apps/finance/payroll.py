"""The pay sheet: one document for one person and one month.

A draft is counted as often as needed: the counted lines (`is_counted`) are replaced,
those written by hand and the advances stay. After it is approved nothing in it
changes. If a lesson of that month is corrected later, the next draft gets a line with
the difference, the same way as `settle` does it for students.
"""

import uuid
from collections import defaultdict
from collections.abc import Collection
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import joinedload, selectinload
from sqlmodel import func, select

from apps import clock
from apps.auth.models import Membership
from apps.auth.tenancy import Tenant
from apps.branch.models import Branch
from apps.crud import one_at_a_time, save
from apps.errors import ApiError, ErrorCode
from apps.finance.models import CashEntry, Payroll, PayrollLine
from apps.finance.pay import calculate
from apps.finance.schemas import (
    AdvanceInput,
    ManualLineInput,
    PayInput,
    PayrollInput,
)
from apps.finance.service import get_shift, reverse_cash_entry
from apps.group.models import Group
from apps.hr.models import SalaryRule
from apps.types import CashCategory, PayrollLineKind, PayrollStatus

WITH_LINES = (
    joinedload(Payroll.membership).joinedload(Membership.user),
    selectinload(Payroll.lines).options(
        joinedload(PayrollLine.group), joinedload(PayrollLine.rule)
    ),
)
LOOK_BACK = 3  # months in which a corrected lesson still changes the pay


async def _lock(
    tenant: Tenant, payroll_id: uuid.UUID, *statuses: PayrollStatus
) -> Payroll:
    payroll = await tenant.get(
        Payroll, payroll_id, selectinload(Payroll.lines), lock=True
    )
    if payroll.status not in statuses:
        raise ApiError(ErrorCode.PAYROLL_STATUS, status=payroll.status.value)
    return payroll


async def _lock_month(tenant: Tenant, period: date) -> None:
    await one_at_a_time(tenant.session, f"payroll {tenant.centre.id} {period}")


# --- counting -------------------------------------------------------------


async def count_month(
    tenant: Tenant, period: date, staff_ids: Collection[uuid.UUID] | None = None
) -> None:
    """Make or refresh the drafts of everybody who has a rule in this month."""
    session = tenant.session
    await _lock_month(tenant, period)
    visible = select(Membership.id).where(*tenant.visible(Membership))
    if staff_ids is not None:
        visible = visible.where(Membership.id.in_(staff_ids))
    people = set((await session.exec(visible)).all())
    existing = await session.exec(
        select(Payroll)
        .where(Payroll.period == period, Payroll.membership_id.in_(people))
        .options(selectinload(Payroll.lines))
    )
    payrolls = {payroll.membership_id: payroll for payroll in existing}
    people -= {
        staff_id
        for staff_id, payroll in payrolls.items()
        if payroll.status is not PayrollStatus.DRAFT
    }

    lines: dict[uuid.UUID, list[PayrollLine]] = defaultdict(list)
    for earning in await calculate(session, period, people):
        if earning.amount:
            lines[earning.staff_id].append(
                PayrollLine(
                    kind=PayrollLineKind.BASE,
                    amount=earning.amount,
                    group_id=earning.group.id if earning.group else None,
                    is_counted=True,
                    earned_for=period,
                    rule_id=earning.rule.id,
                    quantity=round(earning.quantity, 2),
                )
            )
    drafts = [payrolls[staff_id].id for staff_id in people & payrolls.keys()]
    month = period
    for _ in range(LOOK_BACK):
        month = clock.month_of(month - clock.DAY)
        for staff_id, amount in await _differences(tenant, month, people, drafts):
            lines[staff_id].append(
                PayrollLine(
                    kind=PayrollLineKind.CORRECTION,
                    amount=amount,
                    is_counted=True,
                    earned_for=month,
                )
            )

    for staff_id in people & (lines.keys() | payrolls.keys()):
        payroll = payrolls.get(staff_id) or Payroll(
            membership_id=staff_id, period=period, lines=[]
        )
        written = [line for line in payroll.lines if not line.is_counted]
        payroll.lines = [*lines[staff_id], *written]
        session.add(payroll)
    await save(session)


async def _differences(
    tenant: Tenant,
    month: date,
    people: Collection[uuid.UUID],
    drafts: Collection[uuid.UUID],
) -> list[tuple[uuid.UUID, Decimal]]:
    """What has been written for a closed month, against what it gives today."""
    session = tenant.session
    closed = select(Payroll.membership_id).where(
        Payroll.period == month,
        Payroll.status != PayrollStatus.DRAFT,
        Payroll.membership_id.in_(people),
    )
    statement = (
        select(Payroll.membership_id, func.sum(PayrollLine.amount))
        .join(Payroll, Payroll.id == PayrollLine.payroll_id)
        .where(
            PayrollLine.earned_for == month,
            PayrollLine.is_counted,
            Payroll.membership_id.in_(closed),
            Payroll.id.not_in(drafts),
            Payroll.deleted_at.is_(None),
        )
        .group_by(Payroll.membership_id)
    )
    written = dict((await session.exec(statement)).all())
    if not written:
        return []
    now: dict[uuid.UUID, Decimal] = defaultdict(Decimal)
    for earning in await calculate(session, month, written):
        now[earning.staff_id] += earning.amount
    return [
        (staff_id, now[staff_id] - amount)
        for staff_id, amount in written.items()
        if now[staff_id] != amount
    ]


# --- what is written by hand ----------------------------------------------


async def _make_lines(
    tenant: Tenant, lines: list[ManualLineInput]
) -> list[PayrollLine]:
    await tenant.check(*((Group, line.group_id) for line in lines))
    return [PayrollLine(**line.model_dump()) for line in lines]


async def create_payroll(tenant: Tenant, data: PayrollInput) -> Payroll:
    """For somebody without rules."""
    await tenant.check((Membership, data.staff_id))
    payroll = Payroll(membership_id=data.staff_id, period=data.period)
    payroll.lines = await _make_lines(tenant, data.lines)
    await save(tenant.session, payroll)
    return payroll


async def replace_lines(
    tenant: Tenant, payroll_id: uuid.UUID, lines: list[ManualLineInput]
) -> None:
    """Bonuses, penalties and so on. Counted lines and advances stay."""
    payroll = await _lock(tenant, payroll_id, PayrollStatus.DRAFT)
    kept = [
        line
        for line in payroll.lines
        if line.is_counted or line.kind is PayrollLineKind.ADVANCE
    ]
    payroll.lines = [*kept, *await _make_lines(tenant, lines)]
    await save(tenant.session, payroll)


# --- money ----------------------------------------------------------------


async def _give(
    tenant: Tenant,
    payroll: Payroll,
    amount: Decimal,
    data: PayInput,
    description: str | None = None,
) -> CashEntry:
    shift = await get_shift(tenant, data.branch_id, data.method)
    entry = CashEntry(
        branch_id=data.branch_id,
        shift_id=shift.id if shift else None,
        amount=-amount,
        method=data.method,
        category=CashCategory.SALARY,
        payroll_id=payroll.id,
        description=description,
        created_by_id=tenant.id,
    )
    await save(tenant.session, entry, commit=False)
    return entry


async def give_advance(tenant: Tenant, data: AdvanceInput) -> Payroll:
    """Money before the end of the month. It is taken off when the rest is paid."""
    await tenant.check((Membership, data.staff_id), (Branch, data.branch_id))
    await _lock_month(tenant, data.period)
    statement = select(Payroll.id).where(
        Payroll.membership_id == data.staff_id, Payroll.period == data.period
    )
    payroll_id = (await tenant.session.exec(statement)).first()
    if payroll_id is None:
        payroll = Payroll(membership_id=data.staff_id, period=data.period, lines=[])
        await save(tenant.session, payroll, commit=False)
    else:
        payroll = await _lock(tenant, payroll_id, PayrollStatus.DRAFT)
    entry = await _give(tenant, payroll, data.amount, data, data.description)
    payroll.lines.append(
        PayrollLine(
            kind=PayrollLineKind.ADVANCE,
            amount=-data.amount,
            description=data.description,
            cash_entry_id=entry.id,
        )
    )
    await save(tenant.session, payroll)
    return payroll


async def cancel_advance(
    tenant: Tenant, payroll_id: uuid.UUID, line_id: uuid.UUID, reason: str
) -> None:
    payroll = await _lock(tenant, payroll_id, PayrollStatus.DRAFT)
    line = next((line for line in payroll.lines if line.id == line_id), None)
    if line is None or line.cash_entry_id is None:
        raise ApiError(ErrorCode.NOT_FOUND, resource="Advance")
    entry = await tenant.session.get_one(CashEntry, line.cash_entry_id)
    await reverse_cash_entry(tenant, entry, reason)
    payroll.lines.remove(line)
    await save(tenant.session, payroll)


def _can_be_approved(payroll: Payroll) -> bool:
    return bool(payroll.lines) and payroll.total >= 0


async def approve(tenant: Tenant, payroll_id: uuid.UUID, commit: bool = True) -> None:
    payroll = await _lock(tenant, payroll_id, PayrollStatus.DRAFT)
    if not _can_be_approved(payroll):
        raise ApiError(ErrorCode.NOTHING_TO_PAY)
    payroll.status = PayrollStatus.APPROVED
    payroll.approved_by_id = tenant.id
    payroll.approved_at = clock.now()
    await save(tenant.session, payroll, commit=commit)


async def pay(
    tenant: Tenant, payroll_id: uuid.UUID, data: PayInput, commit: bool = True
) -> None:
    await tenant.check((Branch, data.branch_id))
    payroll = await _lock(tenant, payroll_id, PayrollStatus.APPROVED)
    if payroll.total:  # all of it may have been given in advance
        await _give(tenant, payroll, payroll.total, data)
    payroll.status = PayrollStatus.PAID
    payroll.paid_at = clock.now()
    await save(tenant.session, payroll, commit=commit)


async def _of_month(
    tenant: Tenant, period: date, status: PayrollStatus
) -> list[Payroll]:
    """In the same order for everybody, so that two people do not wait for each other."""
    statement = (
        tenant.select(Payroll)
        .where(Payroll.period == period, Payroll.status == status)
        .options(selectinload(Payroll.lines))
        .order_by(Payroll.id)
    )
    return list(await tenant.session.exec(statement))


async def approve_month(tenant: Tenant, period: date) -> int:
    """All drafts of the month. Those that are below zero are left for a person."""
    await _lock_month(tenant, period)
    payrolls = await _of_month(tenant, period, PayrollStatus.DRAFT)
    ready = [payroll.id for payroll in payrolls if _can_be_approved(payroll)]
    for payroll_id in ready:
        await approve(tenant, payroll_id, commit=False)
    await save(tenant.session)
    return len(ready)


async def pay_month(tenant: Tenant, period: date, data: PayInput) -> int:
    """Everybody who is approved: all of them or, if something goes wrong, nobody."""
    await _lock_month(tenant, period)
    payrolls = await _of_month(tenant, period, PayrollStatus.APPROVED)
    for payroll in payrolls:
        await pay(tenant, payroll.id, data, commit=False)
    await save(tenant.session)
    return len(payrolls)


async def step_back(tenant: Tenant, payroll_id: uuid.UUID, reason: str) -> None:
    """Paid by mistake: the money comes back. Approved by mistake: a draft again."""
    payroll = await _lock(
        tenant, payroll_id, PayrollStatus.PAID, PayrollStatus.APPROVED
    )
    if payroll.status is PayrollStatus.APPROVED:
        payroll.status = PayrollStatus.DRAFT
        payroll.approved_by_id = payroll.approved_at = None
    else:
        advances = [line.cash_entry_id for line in payroll.lines if line.cash_entry_id]
        back = select(CashEntry.reverses_id).where(CashEntry.reverses_id.is_not(None))
        statement = select(CashEntry).where(
            CashEntry.payroll_id == payroll.id,
            CashEntry.reverses_id.is_(None),
            CashEntry.id.not_in(advances),
            CashEntry.id.not_in(back),
        )
        for entry in (await tenant.session.exec(statement)).all():
            await reverse_cash_entry(tenant, entry, reason)
        payroll.status, payroll.paid_at = PayrollStatus.APPROVED, None
    await save(tenant.session, payroll)


async def delete_payroll(tenant: Tenant, payroll_id: uuid.UUID) -> None:
    payroll = await _lock(tenant, payroll_id, PayrollStatus.DRAFT)
    if any(line.cash_entry_id for line in payroll.lines):
        raise ApiError(ErrorCode.ADVANCE_GIVEN)
    payroll.deleted_at = clock.now()
    await save(tenant.session, payroll)


async def check_unused(tenant: Tenant, rule: SalaryRule) -> None:
    """A rule that somebody was paid by is ended, not deleted."""
    statement = (
        select(PayrollLine.id)
        .join(Payroll, Payroll.id == PayrollLine.payroll_id)
        .where(
            PayrollLine.rule_id == rule.id,
            Payroll.status != PayrollStatus.DRAFT,
            Payroll.deleted_at.is_(None),
        )
        .limit(1)
    )
    if (await tenant.session.exec(statement)).first():
        raise ApiError(ErrorCode.RULE_USED)
