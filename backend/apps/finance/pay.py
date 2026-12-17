"""How much somebody has earned in a month.

Every formula is a sum over the lessons that were really held and marked:

    percent         of what the lesson cost its students
    percent_paid    the same, but only for the part that they have paid
    per_lesson      for the lesson
    per_hour        for its length
    per_student     value / number of lessons in the month, for each charged student
    per_visit       for each student who came

and `fixed` is for the days of the month. So a substitute gets the lessons that they
have held, a student who came in the middle of the month counts for half, and a full
month is exactly the value of the rule. A person may have several rules: a fixed pay
and a percent on top of it.

Nothing is written here: asking twice gives the same answer (finance/payroll.py writes).
"""

import uuid
from collections import defaultdict
from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import and_, or_
from sqlmodel import func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.auth.models import Membership
from apps.group.models import Group
from apps.hr.models import SalaryRule
from apps.lessons.models import Lesson, LessonAttendance
from apps.payments.billing import SOM, ZERO, in_period, lessons_in_period
from apps.payments.models import LedgerEntry
from apps.types import AttendanceStatus, LedgerKind, LessonStatus, SalaryKind

PERCENTS = (SalaryKind.PERCENT, SalaryKind.PERCENT_PAID)
CAME = (AttendanceStatus.PRESENT, AttendanceStatus.LATE)
# Who has really held the lesson.
TEACHER = func.coalesce(Lesson.substitute_teacher_id, Lesson.teacher_id)


@dataclass
class LessonPay:
    id: uuid.UUID
    starts_at: datetime
    is_substitute: bool
    students: int
    amount: Decimal = ZERO


@dataclass
class Earning:
    """What one rule gives for one group, or for the month if it is fixed."""

    staff_id: uuid.UUID
    rule: SalaryRule
    group: Group | None
    quantity: Decimal = ZERO  # lessons, hours, students, or money for a percent
    exact: Decimal = ZERO
    lessons: list[LessonPay] = field(default_factory=list)
    students: dict[uuid.UUID, Decimal] = field(
        default_factory=lambda: defaultdict(Decimal)
    )

    @property
    def amount(self) -> Decimal:
        return self.exact.quantize(SOM, ROUND_HALF_UP)


@dataclass(frozen=True)
class _Mark:
    student_id: uuid.UUID
    cost: Decimal  # of this lesson for this student, after the discount
    month: Decimal  # which part of the month (or of the course) this lesson is
    is_charged: bool
    came: bool


async def calculate(
    session: AsyncSession, month: date, staff_ids: Collection[uuid.UUID] | None = None
) -> list[Earning]:
    """`month` is its first day. Without `staff_ids`: everybody in the centre."""
    last = clock.next_month(month) - clock.DAY
    statement = (
        select(SalaryRule, Membership.hired_on, Membership.left_on)
        .join(Membership, Membership.id == SalaryRule.membership_id)
        .where(
            SalaryRule.valid_from <= last,
            or_(SalaryRule.valid_to.is_(None), SalaryRule.valid_to >= month),
        )
        .order_by(SalaryRule.created_at, SalaryRule.id)
    )
    if staff_ids is not None:
        statement = statement.where(SalaryRule.membership_id.in_(staff_ids))
    rules: dict[uuid.UUID, list[SalaryRule]] = defaultdict(list)
    earnings: dict[tuple[uuid.UUID, uuid.UUID | None], Earning] = {}
    for rule, hired_on, left_on in await session.exec(statement):
        rules[rule.membership_id].append(rule)
        if rule.kind is SalaryKind.FIXED:
            first = max(month, rule.valid_from, hired_on)
            end = min(last, rule.valid_to or last, left_on or last)
            days = max((end - first).days + 1, 0)
            if days:
                share = Decimal(days) / last.day
                earning = Earning(rule.membership_id, rule, None, share)
                earning.exact = rule.value * share
                earnings[rule.id, None] = earning
    if rules:
        await _add_lessons(session, month, rules, earnings)
    await _name_groups(session, earnings)
    return list(earnings.values())


async def _add_lessons(
    session: AsyncSession,
    month: date,
    rules: dict[uuid.UUID, list[SalaryRule]],
    earnings: dict[tuple[uuid.UUID, uuid.UUID | None], Earning],
) -> None:
    statement = (
        select(Lesson, TEACHER)
        .where(
            Lesson.status == LessonStatus.HELD,
            Lesson.deleted_at.is_(None),
            TEACHER.in_(rules),
            *in_period(month),
        )
        .order_by(Lesson.starts_at, Lesson.id)
    )
    lessons = (await session.exec(statement)).all()
    if not lessons:
        return
    groups = await _get_groups(session, {lesson.group_id for lesson, _ in lessons})
    marks = await _get_marks(session, month, [lesson for lesson, _ in lessons], groups)
    paid: dict[uuid.UUID, Decimal] = {}
    if any(r.kind is SalaryKind.PERCENT_PAID for own in rules.values() for r in own):
        students = {mark.student_id for rows in marks.values() for mark in rows}
        paid = await paid_shares(session, month, students)

    for lesson, teacher_id in lessons:
        for rule in _choose(rules[teacher_id], lesson):
            earning = earnings.setdefault(
                (rule.id, lesson.group_id),
                Earning(teacher_id, rule, groups[lesson.group_id]),
            )
            _add(earning, lesson, marks[lesson.id], paid)


def _choose(rules: list[SalaryRule], lesson: Lesson) -> list[SalaryRule]:
    """The rules of this group, or the general ones if it has none of its own."""
    day = clock.local_date(lesson.starts_at)
    valid = [
        rule
        for rule in rules
        if rule.valid_from <= day and (rule.valid_to is None or day <= rule.valid_to)
    ]
    own = [rule for rule in valid if rule.group_id == lesson.group_id]
    chosen = own or [rule for rule in valid if rule.group_id is None]
    return [rule for rule in chosen if rule.kind is not SalaryKind.FIXED]


def _add(
    earning: Earning,
    lesson: Lesson,
    marks: list[_Mark],
    paid: dict[uuid.UUID, Decimal],
) -> None:
    rule, value = earning.rule, earning.rule.value
    row = LessonPay(
        lesson.id,
        lesson.starts_at,
        lesson.substitute_teacher_id is not None,
        sum(mark.came for mark in marks),
    )
    if rule.kind is SalaryKind.PER_LESSON:
        quantity, row.amount = Decimal(1), value
    elif rule.kind is SalaryKind.PER_HOUR:
        seconds = int((lesson.ends_at - lesson.starts_at).total_seconds())
        quantity = Decimal(seconds) / 3600
        row.amount = value * quantity
    else:
        quantity = ZERO
        rate = value / 100 if rule.kind in PERCENTS else value
        for mark in marks:
            part = _part(rule.kind, mark, paid)
            quantity += part
            row.amount += part * rate
            if part:
                earning.students[mark.student_id] += part * rate
    earning.quantity += quantity
    earning.exact += row.amount
    earning.lessons.append(row)


def _part(kind: SalaryKind, mark: _Mark, paid: dict[uuid.UUID, Decimal]) -> Decimal:
    """What one student adds: money for a percent, otherwise a part of a person."""
    if kind is SalaryKind.PER_VISIT:
        return Decimal(mark.came)
    if not mark.is_charged:
        return ZERO
    if kind is SalaryKind.PERCENT:
        return mark.cost
    if kind is SalaryKind.PERCENT_PAID:
        return mark.cost * paid.get(mark.student_id, Decimal(1))
    return mark.month  # PER_STUDENT


async def _get_groups(
    session: AsyncSession, ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, Group]:
    """Also those that have been deleted since."""
    statement = select(Group).where(Group.id.in_(ids))
    statement = statement.execution_options(include_deleted=True)
    return {group.id: group for group in await session.exec(statement)}


async def _get_marks(
    session: AsyncSession,
    month: date,
    lessons: list[Lesson],
    groups: dict[uuid.UUID, Group],
) -> dict[uuid.UUID, list[_Mark]]:
    numbers = await lessons_in_period(session, groups.values(), month)
    by_id = {lesson.id: lesson for lesson in lessons}
    marks: dict[uuid.UUID, list[_Mark]] = defaultdict(list)
    # Only the columns: a month of a large centre is many thousands of rows.
    statement = select(
        LessonAttendance.lesson_id,
        LessonAttendance.student_id,
        LessonAttendance.price - LessonAttendance.discount,
        LessonAttendance.is_charged,
        LessonAttendance.status,
    ).where(LessonAttendance.lesson_id.in_(by_id))
    for lesson_id, student_id, cost, is_charged, status in await session.exec(
        statement
    ):
        lesson = by_id[lesson_id]
        number = numbers[lesson.group_id]
        marks[lesson_id].append(
            _Mark(
                student_id,
                cost=cost / number,
                month=Decimal(1) / number,
                is_charged=is_charged and not lesson.is_bonus,
                came=status in CAME,
            )
        )
    return marks


async def paid_shares(
    session: AsyncSession, month: date, student_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, Decimal]:
    """Which part of the lessons of this month is paid, for each student.

    Money covers the oldest lessons first. So what is owed today belongs to the newest
    charges, and only what is left of it after the later months belongs to this one.
    """
    last = clock.next_month(month) - clock.DAY
    is_cost = LedgerEntry.kind.in_((LedgerKind.CHARGE, LedgerKind.DISCOUNT))
    # A price for the whole course has no month: the day of the charge decides.
    charged_for = func.coalesce(LedgerEntry.period, LedgerEntry.occurred_on)

    def total(*conditions: Any) -> Any:
        amount = func.sum(LedgerEntry.amount)
        if conditions:
            amount = amount.filter(and_(*conditions))
        return func.coalesce(amount, ZERO)

    statement = (
        select(
            LedgerEntry.student_id,
            total(),
            total(is_cost, charged_for > last),
            total(is_cost, charged_for.between(month, last)),
        )
        .where(LedgerEntry.student_id.in_(student_ids))
        .group_by(LedgerEntry.student_id)
    )
    shares = {}
    for student_id, balance, later, cost in await session.exec(statement):
        if cost < 0:
            debt = max(-balance + later, ZERO)  # `later` is below zero
            shares[student_id] = 1 - min(debt / -cost, Decimal(1))
    return shares


async def _name_groups(
    session: AsyncSession, earnings: dict[tuple[uuid.UUID, uuid.UUID | None], Earning]
) -> None:
    """A fixed pay can be for one group too."""
    fixed = {
        earning.rule.group_id
        for earning in earnings.values()
        if earning.group is None and earning.rule.group_id is not None
    }
    if fixed:
        groups = await _get_groups(session, fixed)
        for earning in earnings.values():
            if earning.group is None and earning.rule.group_id is not None:
                earning.group = groups[earning.rule.group_id]
