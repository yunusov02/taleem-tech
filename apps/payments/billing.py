"""Turns attendance into charges.

Every marked lesson remembers the full price and discount that applied to it. What a
student owes for a period is

    sum(price of the charged lessons) / number of lessons in the period

so twelve lessons out of twelve cost exactly the monthly price, eight out of eight
too, and somebody who came in the middle of the month pays for the rest of it.

`settle` compares this with what is already in the ledger and adds only the
difference. Running it again changes nothing; a cancelled lesson or a corrected mark
simply produces a new difference, and old rows are never touched.
"""

import uuid
from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import ColumnElement
from sqlmodel import func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.centre.models import CentreSettings
from apps.enrollment.models import Discount, Enrollment
from apps.group.models import Group, GroupTime
from apps.group.schedule import slots
from apps.lessons.holidays import get_holidays
from apps.lessons.models import Lesson, LessonAttendance
from apps.payments.models import LedgerEntry
from apps.types import (
    AttendanceStatus,
    DiscountKind,
    LedgerKind,
    LessonStatus,
    PriceType,
)

# There are no coins below one so'm, so a debt with a fraction could never be paid.
SOM = Decimal(1)
ZERO = Decimal(0)

# A moved lesson is still paid for in the month it was planned for.
BILLED_AT = func.coalesce(Lesson.scheduled_for, Lesson.starts_at)


def _round(amount: Decimal) -> Decimal:
    return amount.quantize(SOM, ROUND_HALF_UP)


def price_of(enrollment: Enrollment, group: Group) -> Decimal:
    if group.price_type is PriceType.FREE:
        return ZERO
    return group.price if enrollment.price is None else enrollment.price


def discount_on(discounts: Iterable[Discount], price: Decimal, day: date) -> Decimal:
    """All discounts valid on this day, never more than the price itself."""
    total = ZERO
    for discount in discounts:
        if discount.valid_from <= day and (
            discount.valid_to is None or day <= discount.valid_to
        ):
            percent = discount.kind is DiscountKind.PERCENT
            total += price * discount.value / 100 if percent else discount.value
    return min(_round(total), price)


def is_charged(
    status: AttendanceStatus, price_type: PriceType, rules: CentreSettings
) -> bool:
    if status is AttendanceStatus.EXCUSED:
        return rules.charge_excused
    if status is AttendanceStatus.ABSENT:
        if price_type is PriceType.LESSON:
            return rules.charge_absent_per_lesson
        return rules.charge_absent_monthly
    return True


def period_of(group: Group, day: date) -> date | None:
    """The month, or None: a price per course has one period, the whole course."""
    return None if group.price_type is PriceType.COURSE else clock.month_of(day)


def _in_period(period: date | None) -> list[ColumnElement[bool]]:
    if period is None:
        return []
    return [
        BILLED_AT >= clock.at(period),
        BILLED_AT < clock.at(clock.next_month(period)),
    ]


def _is_billable() -> list[ColumnElement[bool]]:
    return [
        Lesson.deleted_at.is_(None),
        Lesson.status != LessonStatus.CANCELLED,
        Lesson.is_bonus.is_(False),
    ]


async def lessons_in_period(
    session: AsyncSession, group: Group, period: date | None
) -> int:
    """By how many lessons the price is divided."""
    if group.price_type is PriceType.LESSON:
        return 1

    if period is None:
        statement = select(func.count(Lesson.id)).where(
            Lesson.group_id == group.id,
            Lesson.status == LessonStatus.HELD,
            *_is_billable(),
        )
        held = (await session.exec(statement)).one()
        return max(group.lessons_total or 1, held)

    lessons = await session.exec(
        select(BILLED_AT, Lesson.status, Lesson.is_bonus).where(
            Lesson.group_id == group.id,
            Lesson.deleted_at.is_(None),
            *_in_period(period),
        )
    )
    count, existing = 0, Counter()
    for billed_at, status, is_bonus in lessons:
        existing[clock.local_date(billed_at)] += 1
        count += status is not LessonStatus.CANCELLED and not is_bonus

    # Lessons that the schedule asks for but that are not in the table: not created
    # yet, or outside the dates of the group. The month is counted as a whole, so a
    # group that starts on the 16th costs half a month. Compared by day, because a
    # lesson may be held an hour later than planned.
    times = await session.exec(
        select(GroupTime).where(
            GroupTime.group_id == group.id, GroupTime.deleted_at.is_(None)
        )
    )
    last = clock.next_month(period) - clock.DAY
    planned = Counter(
        clock.local_date(slot.starts_at) for slot in slots(times, period, last)
    )
    for day in await get_holidays(session, period, last):
        del planned[day]
    return max(count + (planned - existing).total(), 1)


async def settle(
    session: AsyncSession,
    group: Group,
    day: date,
    *,
    created_by_id: uuid.UUID | None,
    lesson_id: uuid.UUID | None = None,
) -> None:
    """Bring the ledger in line with attendance for the period that contains `day`.

    The caller holds a lock on the group (`lock_group`): otherwise two requests could
    both add the same difference.
    """
    await session.flush()
    period = period_of(group, day)

    attended = await session.exec(
        select(
            LessonAttendance.enrollment_id,
            LessonAttendance.student_id,
            func.sum(LessonAttendance.price),
            func.sum(LessonAttendance.discount),
        )
        .join(Lesson, Lesson.id == LessonAttendance.lesson_id)
        .where(
            Lesson.group_id == group.id,
            LessonAttendance.is_charged,
            *_is_billable(),
            *_in_period(period),
        )
        .group_by(LessonAttendance.enrollment_id, LessonAttendance.student_id)
    )
    posted = await session.exec(
        select(
            LedgerEntry.enrollment_id,
            LedgerEntry.student_id,
            LedgerEntry.kind,
            func.sum(LedgerEntry.amount),
        )
        .where(
            LedgerEntry.group_id == group.id,
            LedgerEntry.period == period,
            LedgerEntry.kind.in_([LedgerKind.CHARGE, LedgerKind.DISCOUNT]),
        )
        .group_by(LedgerEntry.enrollment_id, LedgerEntry.student_id, LedgerEntry.kind)
    )

    number = await lessons_in_period(session, group, period)
    difference: dict[tuple[Any, ...], Decimal] = defaultdict(Decimal)
    for enrollment_id, student_id, price, discount in attended:
        owner = (enrollment_id, student_id)
        difference[*owner, LedgerKind.CHARGE] -= _round(price / number)
        difference[*owner, LedgerKind.DISCOUNT] += _round(discount / number)
    for enrollment_id, student_id, kind, amount in posted:
        difference[enrollment_id, student_id, kind] -= amount

    session.add_all(
        LedgerEntry(
            student_id=student_id,
            branch_id=group.branch_id,
            kind=kind,
            amount=amount,
            occurred_on=clock.today(),
            enrollment_id=enrollment_id,
            group_id=group.id,
            lesson_id=lesson_id,
            period=period,
            created_by_id=created_by_id,
        )
        for (enrollment_id, student_id, kind), amount in difference.items()
        if amount
    )
    await session.flush()


async def lock_group(session: AsyncSession, group_id: uuid.UUID) -> Group:
    """Serialises everything that changes the charges of one group."""
    statement = (
        select(Group)
        .where(Group.id == group_id)
        .with_for_update()
        .execution_options(populate_existing=True, include_deleted=True)
    )
    return (await session.exec(statement)).one()


async def reprice(
    session: AsyncSession,
    enrollment_id: uuid.UUID,
    since: date,
    *,
    created_by_id: uuid.UUID | None,
) -> None:
    """Apply changed discounts to lessons that have already been marked."""
    await session.flush()
    enrollment = await session.get_one(Enrollment, enrollment_id)
    group = await lock_group(session, enrollment.group_id)
    discounts = (
        await session.exec(
            select(Discount).where(Discount.enrollment_id == enrollment_id)
        )
    ).all()
    marked = await session.exec(
        select(LessonAttendance, Lesson.starts_at, BILLED_AT)
        .join(Lesson, Lesson.id == LessonAttendance.lesson_id)
        .where(
            LessonAttendance.enrollment_id == enrollment_id,
            Lesson.starts_at >= clock.at(since),
        )
    )
    periods = {}
    for attendance, starts_at, billed_at in marked:
        attendance.discount = discount_on(
            discounts, attendance.price, clock.local_date(starts_at)
        )
        billed_on = clock.local_date(billed_at)
        periods[period_of(group, billed_on)] = billed_on
    for day in periods.values():
        await settle(session, group, day, created_by_id=created_by_id)


def balance_of(student_id: Any) -> Any:
    """SQL expression: the balance of one student. Below zero is a debt."""
    return (
        select(func.coalesce(func.sum(LedgerEntry.amount), ZERO))
        .where(LedgerEntry.student_id == student_id)
        .correlate_except(LedgerEntry)
        .scalar_subquery()
    )


async def get_balance(session: AsyncSession, student_id: uuid.UUID) -> Decimal:
    return await session.scalar(select(balance_of(student_id)))
