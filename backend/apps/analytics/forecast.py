"""What this month and the next one will bring, if everything goes on as usual.

The lessons that are still to come are known from the schedule, their price from the
places in the groups. What is not known is who will leave, who will come and who will
pay: there the last three months say what is usual. The month in which a centre begins,
or brings all its students over from Excel, is not a usual one: of the others the middle
value is taken, so that one busy September does not promise a busy October.
"""

import uuid
from collections import defaultdict
from datetime import date
from decimal import Decimal
from statistics import median
from typing import Any

from sqlalchemy import case
from sqlalchemy.orm import contains_eager, selectinload
from sqlmodel import func, select

from apps import clock
from apps.analytics.students import (
    RECENT,
    count_students,
    earned_by_month,
    months_until,
)
from apps.auth.tenancy import Tenant
from apps.enrollment.models import Enrollment
from apps.finance.report import in_branch
from apps.group.models import Group
from apps.payments.billing import (
    ZERO,
    discount_on,
    lesson_days,
    price_of,
    round_money,
)
from apps.payments.models import Payment
from apps.types import (
    EnrollmentStatus,
    GroupStatus,
    PaymentKind,
    PaymentStatus,
    PriceType,
)


async def _places(tenant: Tenant) -> list[Enrollment]:
    """Frozen places bring nothing while they are frozen."""
    statement = (
        tenant.select(Enrollment)
        .join(Group, Group.id == Enrollment.group_id)
        .where(
            Enrollment.status == EnrollmentStatus.ACTIVE,
            Group.status == GroupStatus.ACTIVE,
        )
        .options(contains_eager(Enrollment.group), selectinload(Enrollment.discounts))
    )
    return list((await tenant.session.exec(statement)).all())


async def _price_of_lessons(
    tenant: Tenant, places: list[Enrollment], month: date, since: date
) -> Decimal:
    """What the lessons of a month cost that are held on `since` or later."""
    groups = {place.group_id: place.group for place in places}
    days = await lesson_days(tenant.session, groups, month) if groups else {}
    total = ZERO
    for place in places:
        group = place.group
        dates = days[group.id]
        left = [
            day
            for day in dates
            if day >= since
            and day >= place.joined_on
            and (group.ends_on is None or day <= group.ends_on)
        ]
        if not left:
            continue
        price = price_of(place, group)
        price -= discount_on(place.discounts, price, left[0])
        if group.price_type is PriceType.MONTHLY:
            total += price * len(left) / len(dates)
        elif group.price_type is PriceType.COURSE:
            total += price * len(left) / max(group.lessons_total or 1, 1)
        else:
            total += price * len(left)
    return total


async def _received_by_month(tenant: Tenant, months: list[date]) -> dict[date, Decimal]:
    local = func.timezone(clock.TIMEZONE.key, Payment.paid_at)
    month = func.date(func.date_trunc("month", local))
    amount = case(
        (Payment.kind == PaymentKind.REFUND, -Payment.amount), else_=Payment.amount
    )
    statement = (
        select(month, func.sum(amount))
        .where(
            Payment.status == PaymentStatus.APPROVED,
            Payment.paid_at >= clock.at(months[0]),
            *tenant.visible(Payment),
        )
        .group_by(month)
    )
    rows = (await tenant.session.exec(statement)).all()
    return defaultdict(lambda: ZERO, rows)


async def get_forecast(tenant: Tenant, branch_id: uuid.UUID | None) -> dict[str, Any]:
    tenant = await in_branch(tenant, branch_id)
    today = clock.today()
    this, following = clock.month_of(today), clock.next_month(clock.month_of(today))
    months = months_until(this, RECENT + 1)
    people = {row["month"]: row for row in await count_students(tenant, months)}
    earned = await earned_by_month(tenant, months)
    received = await _received_by_month(tenant, months)
    # A month before the centre has begun says nothing about what is usual.
    usual = [month for month in months if month != this and month in earned]

    places = await _places(tenant)
    students = len({place.student_id for place in places})
    until_now = earned.get(this, (ZERO, 0))[0]
    # Today's lessons are counted when somebody has marked them.
    rest = await _price_of_lessons(tenant, places, this, today + clock.DAY)
    full = await _price_of_lessons(tenant, places, following, following)

    def in_a_month(key: str) -> Decimal | None:
        counts = [people[month][key] for month in usual if people[month]["before"]]
        return round(Decimal(median(counts)), 1) if counts else None

    owed = sum((earned[month][0] for month in usual), ZERO)
    paid = sum((received[month] for month in usual), ZERO)
    share = min(paid / owed, Decimal(1)) if owed > 0 else None
    came, left = in_a_month("came"), in_a_month("left")
    change = (came or ZERO) - (left or ZERO)
    expected = full * (students + change) / students if students else ZERO
    return {
        "this_month": {
            "month": this,
            "earned": until_now,
            "expected": round_money(until_now + rest),
            "received": received[this],
        },
        "next_month": {
            "month": following,
            "if_nothing_changes": round_money(full),
            "expected": round_money(max(expected, ZERO)),
            "to_receive": (
                round_money(max(expected, ZERO) * share) if share is not None else None
            ),
            "students": max(round(students + change), 0),
        },
        "usual": {
            "months": len(usual),
            "came": came,
            "left": left,
            "paid_percent": round(share * 100) if share is not None else None,
        },
        "students": students,
        "history": [
            {
                "month": month,
                "earned": earned.get(month, (ZERO, 0))[0],
                "received": received[month],
            }
            for month in usual
        ],
    }
