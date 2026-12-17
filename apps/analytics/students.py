"""How long students stay, and how much they bring.

"Studying on a day" means having a place in some group on that day, frozen or not.
Moving to another group is therefore not a loss, and neither is a break of a few days
within a month. Their last day counts as the day on which they left.
"""

import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import Date, and_, cast, or_
from sqlalchemy.dialects.postgresql import ARRAY
from sqlmodel import func, select

from apps import clock
from apps.auth.tenancy import Tenant
from apps.enrollment.models import Enrollment
from apps.finance.report import charged_for, in_branch
from apps.payments.billing import ZERO, round_money
from apps.payments.models import LedgerEntry
from apps.types import EnrollmentStatus, LedgerKind

HISTORY = 12  # months
RECENT = 3  # months that say what is usual here


def months_until(last: date, count: int) -> list[date]:
    return [clock.months_later(last, -n) for n in reversed(range(count))]


def last_day(month: date) -> date:
    return min(clock.next_month(month) - clock.DAY, clock.today())


def _days(days: Sequence[date]) -> Any:
    """A list of days as a table, so that one query answers for all of them."""
    column = func.unnest(cast(list(days), ARRAY(Date)))
    return select(column.label("day")).subquery("days")


def _here_on(day: Any) -> Any:
    return and_(
        Enrollment.deleted_at.is_(None),
        Enrollment.joined_on <= day,
        or_(
            Enrollment.left_on.is_(None),
            Enrollment.left_on > day,
            # In the new group from the next morning on.
            and_(
                Enrollment.left_on == day,
                Enrollment.status == EnrollmentStatus.TRANSFERRED,
            ),
        ),
    )


async def count_students(tenant: Tenant, months: Sequence[date]) -> list[dict]:
    """By month: who was here at the end, who was new and who was not here any more."""
    first_day = months[0] - clock.DAY
    ends = [first_day, *map(last_day, months)]
    days = _days(ends)
    here = (
        select(Enrollment.student_id, days.c.day)
        .join(days, _here_on(days.c.day))
        .where(*tenant.visible(Enrollment))
        .distinct()
        .subquery("here")
    )
    people: dict[date, set[uuid.UUID]] = {day: set() for day in ends}
    statement = select(here.c.student_id, here.c.day)
    for student_id, day in await tenant.session.exec(statement):
        people[day].add(student_id)
    short = await _short_stays(tenant, months)
    rows = []
    for month, before, end in zip(months, ends, ends[1:], strict=False):
        passed = short[month] - people[before] - people[end]
        rows.append(
            {
                "month": month,
                "studying": len(people[end]),
                "came": len(people[end] - people[before]) + len(passed),
                "left": len(people[before] - people[end]) + len(passed),
                "before": len(people[before]),
            }
        )
    return rows


async def _short_stays(
    tenant: Tenant, months: Sequence[date]
) -> dict[date, set[uuid.UUID]]:
    """Who came and left within one month: at its ends there is no trace of them."""
    month = cast(func.date_trunc("month", Enrollment.joined_on), Date)
    statement = select(month, Enrollment.student_id).where(
        Enrollment.deleted_at.is_(None),
        month.in_(months),
        month == cast(func.date_trunc("month", Enrollment.left_on), Date),
        *tenant.visible(Enrollment),
    )
    found: dict[date, set[uuid.UUID]] = defaultdict(set)
    for day, student_id in await tenant.session.exec(statement):
        found[day].add(student_id)
    return found


async def count_cohorts(tenant: Tenant, months: Sequence[date]) -> list[dict]:
    """Of those who began in a month, how many are still here N months later."""
    began = (
        select(
            Enrollment.student_id,
            cast(func.date_trunc("month", func.min(Enrollment.joined_on)), Date).label(
                "month"
            ),
        )
        .where(Enrollment.deleted_at.is_(None), *tenant.visible(Enrollment))
        .group_by(Enrollment.student_id)
        .subquery("began")
    )
    sizes = dict(
        (
            await tenant.session.exec(
                select(began.c.month, func.count())
                .where(began.c.month.in_(months))
                .group_by(began.c.month)
            )
        ).all()
    )
    days = _days([last_day(month) for month in months])
    stayed = (
        select(
            began.c.month,
            days.c.day,
            func.count(func.distinct(Enrollment.student_id)),
        )
        .select_from(began)
        .join(Enrollment, Enrollment.student_id == began.c.student_id)
        .join(days, _here_on(days.c.day))
        .where(began.c.month.in_(months), *tenant.visible(Enrollment))
        .group_by(began.c.month, days.c.day)
    )
    counts = {(month, day): n for month, day, n in await tenant.session.exec(stayed)}
    return [
        {
            "month": month,
            "students": sizes[month],
            "stayed": [
                counts.get((month, last_day(later)), 0)
                for later in months
                if later >= month
            ],
        }
        for month in months
        if month in sizes
    ]


async def earned_by_month(
    tenant: Tenant, months: Sequence[date]
) -> dict[date, tuple[Decimal, int]]:
    """What the lessons cost after discounts, and how many students they were for."""
    month = charged_for().label("month")
    statement = (
        select(
            month,
            -func.sum(LedgerEntry.amount),
            func.count(func.distinct(LedgerEntry.student_id)),
        )
        .where(
            LedgerEntry.kind.not_in((LedgerKind.PAYMENT, LedgerKind.REFUND)),
            month.in_(months),
            *tenant.visible(LedgerEntry),
        )
        .group_by(month)
    )
    return {
        month: (amount, people)
        for month, amount, people in await tenant.session.exec(statement)
    }


def _value_of(
    rows: Sequence[dict], earned: dict[date, tuple[Decimal, int]]
) -> dict[str, Any]:
    """What one student brings while they are here.

    A month is what they pay on average. How many months they stay follows from how
    many leave: if one of twenty leaves every month, they stay for twenty months.
    """
    recent = [row for row in rows if row["month"] in earned]
    amount = sum((earned[row["month"]][0] for row in recent), ZERO)
    people = sum(earned[row["month"]][1] for row in recent)
    were_here = sum(row["before"] + row["came"] for row in recent)
    left = sum(row["left"] for row in recent)
    per_month = round_money(amount / people) if people else None
    stay = Decimal(were_here) / left if left else None
    return {
        "per_month": per_month,
        "left_percent": (
            round(Decimal(left * 100) / were_here, 1) if were_here else None
        ),
        "stays_months": round(stay, 1) if stay else None,
        "lifetime": round_money(per_month * stay) if per_month and stay else None,
    }


async def get_lifetime(tenant: Tenant) -> Decimal | None:
    """What one student brings from the first month to the last one (LTV)."""
    last = clock.month_of(clock.month_of(clock.today()) - clock.DAY)
    whole = months_until(last, RECENT)
    rows = await count_students(tenant, whole)
    return _value_of(rows, await earned_by_month(tenant, whole))["lifetime"]


async def get_students(tenant: Tenant, branch_id: uuid.UUID | None) -> dict[str, Any]:
    tenant = await in_branch(tenant, branch_id)
    this = clock.month_of(clock.today())
    months = months_until(this, HISTORY)
    rows = await count_students(tenant, months)
    while len(rows) > 1 and not rows[0]["studying"] and not rows[0]["before"]:
        rows.pop(0)  # the centre did not work yet
    whole = [month for month in months if month != this][-RECENT:]
    earned = await earned_by_month(tenant, whole)
    return {
        "months": rows,
        "cohorts": await count_cohorts(tenant, months),
        "value": _value_of([row for row in rows if row["month"] in whole], earned),
    }
