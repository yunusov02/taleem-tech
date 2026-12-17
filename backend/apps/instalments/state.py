"""What has been paid of a plan, and what is asked for today.

The money that has come since the agreement pays for whatever was due first: a part of
the plan, or the lessons of a month on the payment day of the centre. So a family that
pays for the new month in time and the old debt in parts is never late, and nobody has
to say what a payment was for.
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from sqlalchemy import case
from sqlalchemy.orm import joinedload, selectinload
from sqlmodel import func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.centre.service import get_settings
from apps.instalments.models import InstalmentPart, InstalmentPlan
from apps.payments.models import LedgerEntry
from apps.types import InstalmentState, LedgerKind

ZERO = Decimal(0)
LESSONS = (LedgerKind.CHARGE, LedgerKind.DISCOUNT)


@dataclass
class Due:
    """Something that has to be paid until a day."""

    due_on: date
    amount: Decimal
    part: InstalmentPart | None = None  # empty: it is not from the plan
    paid: Decimal = ZERO

    @property
    def left(self) -> Decimal:
        return self.amount - self.paid


@dataclass(frozen=True)
class PlanState:
    plan: InstalmentPlan
    dues: list[Due] = field(default_factory=list)  # in the order they are paid

    @property
    def parts(self) -> list[Due]:
        return [due for due in self.dues if due.part]

    @property
    def is_done(self) -> bool:
        return not any(part.left for part in self.parts)

    @property
    def next_part(self) -> Due | None:
        return next((part for part in self.parts if part.left), None)

    def asked(self, day: date | None = None) -> Decimal:
        """How much should have been paid by the end of this day, and has not been."""
        day = day or clock.today()
        return sum((due.left for due in self.dues if due.due_on <= day), ZERO)

    def missed(self, day: date) -> date | None:
        """The last day until this one on which something should have been paid."""
        return max(
            (due.due_on for due in self.dues if due.due_on <= day and due.left),
            default=None,
        )

    @property
    def late(self) -> Decimal:
        """The day itself is not over yet."""
        return self.asked(clock.today() - clock.DAY)

    @property
    def state(self) -> InstalmentState:
        return InstalmentState.LATE if self.late else InstalmentState.KEPT


def pay_day(day: date, of_month: int) -> date:
    """Until when the lessons of this day have to be paid for."""
    due = day.replace(day=of_month)
    return due if due >= day else clock.months_later(due, 1)


@dataclass
class Sums:
    """Of one student: what the ledger says."""

    owed: Decimal = ZERO  # on the day of the agreement
    fresh: Decimal = ZERO  # lessons in it that nobody had asked to pay for yet
    money: Decimal = ZERO  # since then
    lessons: dict[date, Decimal] = field(  # since then, by the day to pay for them
        default_factory=lambda: defaultdict(Decimal)
    )


def work_out(plan: InstalmentPlan, sums: Sums, of_month: int) -> PlanState:
    agreed_on = clock.local_date(plan.created_at)
    money = sums.money
    dues = [Due(part.due_on, part.amount, part) for part in plan.parts]
    # What the plan says nothing about is not postponed by it.
    rest = sums.owed - plan.amount
    fresh = max(min(rest, sums.fresh), ZERO)
    others = [(agreed_on, rest - fresh), (pay_day(agreed_on, of_month), fresh)]
    for due_on, amount in (*others, *sums.lessons.items()):
        if amount > 0:
            dues.append(Due(due_on, amount))
        else:
            money -= amount  # lessons that were taken back, or the debt was smaller
    if money < 0:  # a correction that makes the debt bigger
        dues.append(Due(agreed_on, -money))
    dues.sort(key=lambda due: (due.due_on, due.part is None))
    for due in dues:
        due.paid = min(due.amount, max(money, ZERO))
        money -= due.paid
    return PlanState(plan, dues)


async def read_plans(
    session: AsyncSession,
    student_ids: Iterable[uuid.UUID] | None = None,
    *,
    with_students: bool = False,
) -> dict[uuid.UUID, PlanState]:
    """The open plans of the centre, or of these students."""
    wanted = [InstalmentPlan.closed_at.is_(None)]
    if student_ids is not None:
        wanted.append(InstalmentPlan.student_id.in_(set(student_ids)))
    statement = (
        select(InstalmentPlan)
        .where(*wanted)
        .options(selectinload(InstalmentPlan.parts))
    )
    if with_students:
        statement = statement.options(joinedload(InstalmentPlan.student))
    plans = {plan.student_id: plan for plan in await session.exec(statement)}
    if not plans:
        return {}

    is_old = LedgerEntry.created_at <= InstalmentPlan.created_at
    is_recent = LedgerEntry.occurred_on > func.date(InstalmentPlan.created_at) - 32
    is_lesson = LedgerEntry.kind.in_(LESSONS)
    day = case((is_recent & is_lesson, LedgerEntry.occurred_on), else_=None)
    rows = (
        select(LedgerEntry.student_id, is_old, day, func.sum(LedgerEntry.amount))
        .join(InstalmentPlan, InstalmentPlan.student_id == LedgerEntry.student_id)
        .where(*wanted)
        .group_by(LedgerEntry.student_id, is_old, day)
    )
    of_month = (await get_settings(session)).payment_due_day
    sums: dict[uuid.UUID, Sums] = defaultdict(Sums)
    for student_id, was_before, lesson_day, amount in await session.exec(rows):
        one = sums[student_id]
        pay_on = lesson_day and pay_day(lesson_day, of_month)
        if was_before:
            one.owed -= amount
            agreed_on = clock.local_date(plans[student_id].created_at)
            if pay_on and pay_on > agreed_on:
                one.fresh -= amount
        elif pay_on:
            one.lessons[pay_on] -= amount
        else:
            one.money += amount
    return {
        student_id: work_out(plan, sums[student_id], of_month)
        for student_id, plan in plans.items()
    }


async def read_plan(session: AsyncSession, student_id: uuid.UUID) -> PlanState | None:
    return (await read_plans(session, [student_id])).get(student_id)


async def close_kept(session: AsyncSession) -> None:
    """Every night: a payment can be cancelled on its own day only."""
    for plan in (await read_plans(session)).values():
        if plan.is_done:
            plan.plan.closed_at = clock.now()
            plan.plan.is_kept = True
    await session.flush()
