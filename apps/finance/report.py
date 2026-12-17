"""Profit and loss of a month, and of every group.

Money counts for the month it was earned in, not for the day it was paid on:

    income      what the lessons cost the students, after discounts (the ledger), and
                other income
    expenses    salaries of the month (the pay sheets; where there is none yet, what
                finance/pay.py counts today) and the rest of the cash book

Money moved between cash boxes and the owner's own money are neither.
"""

import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import ColumnElement, Date, cast, or_
from sqlmodel import func, select

from apps import clock
from apps.auth.models import Membership
from apps.auth.tenancy import Tenant
from apps.branch.models import Branch
from apps.crud import one_at_a_time, save
from apps.errors import ApiError, ErrorCode
from apps.finance.models import Budget, CashEntry, Payroll, PayrollLine
from apps.finance.pay import calculate
from apps.finance.schemas import INCOME, NOT_PROFIT, BudgetInput
from apps.group.models import Group
from apps.hr.models import SalaryRule
from apps.lessons.models import Lesson
from apps.payments.billing import ZERO, in_period
from apps.payments.models import LedgerEntry
from apps.types import CashCategory, LedgerKind, LessonStatus, PayrollLineKind

MONTHS = 6  # in the chart
LESSONS = CashCategory.STUDENT_PAYMENT  # here: what the lessons cost
Amounts = dict[CashCategory, Decimal]


def _month(moment: Any) -> ColumnElement[date]:
    local = func.timezone(clock.TIMEZONE.key, moment)
    return cast(func.date_trunc("month", local), Date)


async def in_branch(tenant: Tenant, branch_id: uuid.UUID | None) -> Tenant:
    """As if this person worked only in this branch."""
    if branch_id is None:
        return tenant
    await tenant.check((Branch, branch_id))
    return replace(tenant, branch_ids=frozenset({branch_id}))


# --- where the numbers come from ------------------------------------------


def _charged_for() -> Any:
    """A price for the whole course has no month: the day of the charge decides."""
    day = func.date_trunc("month", LedgerEntry.occurred_on)
    return func.coalesce(LedgerEntry.period, cast(day, Date))


async def _lessons(tenant: Tenant, months: Sequence[date]) -> dict[date, Decimal]:
    month = _charged_for().label("month")
    statement = (
        select(month, -func.sum(LedgerEntry.amount))
        .where(
            LedgerEntry.kind.not_in((LedgerKind.PAYMENT, LedgerKind.REFUND)),
            month.in_(months),
            *tenant.visible(LedgerEntry),
        )
        .group_by(month)
    )
    return dict((await tenant.session.exec(statement)).all())


async def _cash(tenant: Tenant, months: Sequence[date]) -> dict[date, Amounts]:
    month = func.coalesce(CashEntry.period, _month(CashEntry.occurred_at))
    statement = (
        select(month, CashEntry.category, func.sum(CashEntry.amount))
        .where(
            CashEntry.category.not_in(
                (*NOT_PROFIT, CashCategory.STUDENT_PAYMENT, CashCategory.SALARY)
            ),
            month.in_(months),
            *tenant.visible(CashEntry),
        )
        .group_by(month, CashEntry.category)
    )
    amounts: dict[date, Amounts] = defaultdict(dict)
    for period, category, amount in await tenant.session.exec(statement):
        amounts[period][category] = amount if category in INCOME else -amount
    return amounts


async def _salaries(
    tenant: Tenant, months: Sequence[date]
) -> dict[tuple[date, uuid.UUID | None], Decimal]:
    """By month and group. Without a group: a fixed pay, a bonus, the office."""
    session = tenant.session
    statement = (
        select(Payroll.period, PayrollLine.group_id, func.sum(PayrollLine.amount))
        .join(Payroll, Payroll.id == PayrollLine.payroll_id)
        .where(
            PayrollLine.kind != PayrollLineKind.ADVANCE,
            Payroll.period.in_(months),
        )
        .group_by(Payroll.period, PayrollLine.group_id)
    )
    amounts: dict[tuple[date, uuid.UUID | None], Decimal] = defaultdict(Decimal)
    for period, group_id, amount in await session.exec(statement):
        amounts[period, group_id] += amount

    written = select(Payroll.period, Payroll.membership_id)
    written = written.where(Payroll.period.in_(months))
    existing = set((await session.exec(written)).all())
    rules = (
        await session.exec(
            select(
                SalaryRule.membership_id, SalaryRule.valid_from, SalaryRule.valid_to
            ).join(Membership, Membership.id == SalaryRule.membership_id)
        )
    ).all()
    for month in months:
        last = clock.next_month(month) - clock.DAY
        missing = {
            staff_id
            for staff_id, valid_from, valid_to in rules
            if valid_from <= last
            and (valid_to is None or valid_to >= month)
            and (month, staff_id) not in existing
        }
        if missing:
            for earning in await calculate(session, month, missing):
                group_id = earning.group.id if earning.group else None
                amounts[month, group_id] += earning.amount
    return amounts


async def _salaries_by_month(
    tenant: Tenant, months: Sequence[date]
) -> tuple[dict[date, Decimal], dict[date, Decimal]]:
    """What belongs to the branches of this person, and what belongs to no branch."""
    amounts = await _salaries(tenant, months)
    if tenant.branch_ids is not None:
        groups = select(Group.id).where(Group.branch_id.in_(tenant.branch_ids))
        groups = groups.execution_options(include_deleted=True)
        own = set((await tenant.session.exec(groups)).all())
    total: dict[date, Decimal] = defaultdict(Decimal)
    common: dict[date, Decimal] = defaultdict(Decimal)
    for (month, group_id), amount in amounts.items():
        if tenant.branch_ids is None or group_id in own:
            total[month] += amount
        elif group_id is None:
            common[month] += amount
    return total, common


# --- profit and loss ------------------------------------------------------


def _split(amounts: Amounts) -> tuple[Decimal, Decimal]:
    income = sum((v for key, v in amounts.items() if key in INCOME), ZERO)
    return income, sum(amounts.values(), ZERO) - income


async def get_profit(
    tenant: Tenant, month: date, branch_id: uuid.UUID | None
) -> dict[str, Any]:
    tenant = await in_branch(tenant, branch_id)
    months = [month]
    while len(months) < MONTHS:
        months.insert(0, clock.month_of(months[0] - clock.DAY))

    lessons = await _lessons(tenant, months)
    cash = await _cash(tenant, months)
    salaries, common = await _salaries_by_month(tenant, months)
    by_month: dict[date, Amounts] = {
        one: {
            LESSONS: lessons.get(one, ZERO),
            CashCategory.SALARY: salaries.get(one, ZERO),
            **cash.get(one, {}),
        }
        for one in months
    }
    plan = await _get_plan(tenant, month, branch_id)
    now, before = by_month[month], by_month[months[-2]]
    income, expense = _split(now)
    received = select(func.coalesce(func.sum(CashEntry.amount), ZERO)).where(
        CashEntry.category == CashCategory.STUDENT_PAYMENT,
        _month(CashEntry.occurred_at) == month,
        *tenant.visible(CashEntry),
    )
    return {
        "month": month,
        "income": income,
        "expense": expense,
        "profit": income - expense,
        "received": (await tenant.session.exec(received)).one(),
        "common_salaries": common.get(month, ZERO),
        "rows": [
            {
                "category": category,
                "is_income": category in INCOME,
                "amount": now.get(category, ZERO),
                "previous": before.get(category, ZERO),
                "plan": plan.get(category),
            }
            for category in CashCategory
            if category not in NOT_PROFIT
            and (now.get(category) or before.get(category) or category in plan)
        ],
        "months": [
            {"month": one, "income": income, "expense": expense}
            for one, (income, expense) in (
                (one, _split(amounts)) for one, amounts in by_month.items()
            )
        ],
    }


# --- plan -----------------------------------------------------------------


async def _get_plan(
    tenant: Tenant, month: date, branch_id: uuid.UUID | None
) -> Amounts:
    """The plan of the whole centre, or the sum of its branches if there is none."""
    statement = select(Budget).where(Budget.month == month)
    if tenant.branch_ids is not None:
        statement = statement.where(Budget.branch_id.in_(tenant.branch_ids))
    lines = (await tenant.session.exec(statement)).all()
    whole = [line for line in lines if line.branch_id is None]
    plan: Amounts = defaultdict(Decimal)
    for line in whole or lines:
        plan[line.category] += line.amount
    return dict(plan)


async def set_plan(tenant: Tenant, data: BudgetInput) -> None:
    """The whole plan of one month. What is left out is not planned."""
    if data.branch_id is None and tenant.branch_ids is not None:
        raise ApiError(ErrorCode.FORBIDDEN)
    await tenant.check((Branch, data.branch_id))
    session = tenant.session
    await one_at_a_time(session, f"budget {data.month}")
    old = select(Budget).where(
        Budget.month == data.month,
        (
            Budget.branch_id == data.branch_id
            if data.branch_id
            else Budget.branch_id.is_(None)
        ),
    )
    rows = {row.category: row for row in await session.exec(old)}
    for line in data.lines:
        row = rows.pop(line.category, None)
        if row is None:
            row = Budget(
                month=data.month, branch_id=data.branch_id, category=line.category
            )
        row.amount = line.amount
        session.add(row)
    for row in rows.values():
        await session.delete(row)
    await save(session)


# --- groups ---------------------------------------------------------------


async def get_groups(
    tenant: Tenant, month: date, branch_id: uuid.UUID | None
) -> dict[str, Any]:
    """What is left of the price of the lessons after the teacher and the common costs.

    Common costs (rent, the office, advertising) are shared by the hours of lessons:
    a group that takes the room twice as long pays twice as much of the rent.
    """
    tenant = await in_branch(tenant, branch_id)
    session = tenant.session
    charged = await session.exec(
        select(
            LedgerEntry.group_id,
            -func.sum(LedgerEntry.amount),
            func.count(func.distinct(LedgerEntry.student_id)),
        )
        .where(
            LedgerEntry.group_id.is_not(None),
            LedgerEntry.kind.in_((LedgerKind.CHARGE, LedgerKind.DISCOUNT)),
            _charged_for() == month,
            *tenant.visible(LedgerEntry),
        )
        .group_by(LedgerEntry.group_id)
    )
    income = {group_id: (amount, people) for group_id, amount, people in charged}
    seconds = func.extract("epoch", Lesson.ends_at - Lesson.starts_at)
    held = await session.exec(
        select(Lesson.group_id, func.count(Lesson.id), func.sum(seconds) / 3600)
        .where(
            Lesson.status == LessonStatus.HELD,
            Lesson.deleted_at.is_(None),
            *in_period(month),
            *tenant.visible(Lesson),
        )
        .group_by(Lesson.group_id)
    )
    lessons = {group_id: (number, hours) for group_id, number, hours in held}
    salaries = await _salaries(tenant, [month])
    teachers = {group_id: amount for (_, group_id), amount in salaries.items()}

    groups = select(Group).where(
        or_(
            Group.id.in_(income.keys() | lessons.keys()),
            Group.id.in_([group_id for group_id in teachers if group_id]),
        ),
        *tenant.visible(Group),
    )
    groups = groups.execution_options(include_deleted=True)
    rows = list(await session.exec(groups))

    cash = (await _cash(tenant, [month])).get(month, {})
    common = _split(cash)[1]
    if tenant.branch_ids is None:
        common += teachers.get(None, ZERO)
    hours = sum((lessons.get(group.id, (0, ZERO))[1] for group in rows), ZERO)
    report = []
    for group in rows:
        number, own_hours = lessons.get(group.id, (0, ZERO))
        amount, students = income.get(group.id, (ZERO, 0))
        teacher = teachers.get(group.id, ZERO)
        share = common * own_hours / hours if hours else ZERO
        report.append(
            {
                "id": group.id,
                "name": group.name,
                "students": students,
                "max_students": group.max_students,
                "lessons": number,
                "income": amount,
                "teacher": teacher,
                "common": round(share),
                "profit": amount - teacher - round(share),
            }
        )
    report.sort(key=lambda row: (row["profit"], row["name"]))
    return {"month": month, "common": common, "groups": report}
