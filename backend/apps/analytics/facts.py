"""What is known about every student at one moment: now, or on some day in the past.

The same questions for both, so that what we say today can be checked against what has
happened since.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Protocol

from sqlalchemy import and_, or_
from sqlmodel import func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.enrollment.models import Enrollment, Freeze
from apps.group.service import TAKES_PLACE
from apps.instalments.state import read_plans
from apps.lessons.models import Lesson, LessonAttendance
from apps.payments.billing import ZERO
from apps.payments.models import LedgerEntry, Payment
from apps.study.models import Homework, HomeworkMark
from apps.types import (
    AttendanceStatus,
    EnrollmentStatus,
    HomeworkStatus,
    InstalmentState,
    PaymentKind,
    PaymentStatus,
)

CAME = (AttendanceStatus.PRESENT, AttendanceStatus.LATE)
MONTH = timedelta(days=30)
ENOUGH = 4  # marks: from fewer nothing follows


class Viewer(Protocol):
    """Whose eyes: a person (`Tenant`), or the centre itself in the background."""

    session: AsyncSession
    visible: Callable[[Any], list]


@dataclass
class Facts:
    groups: int = 0
    months: float = 0  # since the first lesson here, without counting breaks
    missed: int = 0  # lessons in a row until now
    share: int | None = None  # percent of lessons they came to, of a month
    share_before: int | None = None  # of the month before
    grade: Decimal | None = None
    debt: Decimal = ZERO  # only of those who have paid nothing for a month
    homework_missed: int = 0
    frozen_days: int = 0


People = dict[uuid.UUID, Facts]


def here_on(day: Any) -> Any:
    """A place in a group on that day. Their last day is the one on which they left."""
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


class _Moment:
    def __init__(self, day: date | None):
        self.is_now = day is None
        self.day = day or clock.today()
        # The whole day has passed.
        self.moment: datetime = (
            clock.now() if day is None else clock.at(day + clock.DAY)
        )
        self.month_ago = self.day - MONTH

    @property
    def here(self) -> Any:
        if self.is_now:
            return and_(
                Enrollment.deleted_at.is_(None), Enrollment.status.in_(TAKES_PLACE)
            )
        return here_on(self.day)

    def frozen(self) -> Any:
        return and_(
            Freeze.deleted_at.is_(None),
            Freeze.starts_on <= self.day,
            or_(Freeze.ends_on.is_(None), Freeze.ends_on >= self.day),
        )

    @property
    def comes(self) -> Any:
        """Has a place and is not on a break."""
        if self.is_now:
            return and_(
                Enrollment.deleted_at.is_(None),
                Enrollment.status == EnrollmentStatus.ACTIVE,
            )
        pauses = select(Freeze.id).where(
            Freeze.enrollment_id == Enrollment.id, self.frozen()
        )
        return and_(here_on(self.day), ~pauses.exists())

    @property
    def rests(self) -> Any:
        if self.is_now:
            return and_(
                Enrollment.deleted_at.is_(None),
                Enrollment.status == EnrollmentStatus.FROZEN,
            )
        return here_on(self.day)


async def read_facts(
    viewer: Viewer, day: date | None = None, *, with_money: bool = True
) -> People:
    """Of everybody who studied on that day. Without a day: now."""
    when = _Moment(day)
    people = await _studying(viewer, when)
    await _attendance(viewer, when, people)
    if with_money:
        await _debts(viewer, when, people)
    await _homework(viewer, when, people)
    await _breaks(viewer, when, people)
    return people


async def _studying(viewer: Viewer, when: _Moment) -> People:
    here = (
        select(Enrollment.student_id, func.count().label("groups"))
        .where(when.here, *viewer.visible(Enrollment))
        .group_by(Enrollment.student_id)
        .subquery("here")
    )
    statement = (
        select(here.c.student_id, here.c.groups, func.min(Enrollment.joined_on))
        .join(Enrollment, Enrollment.student_id == here.c.student_id)
        .where(Enrollment.deleted_at.is_(None))
        .group_by(here.c.student_id, here.c.groups)
    )
    return {
        student_id: Facts(groups=groups, months=max((when.day - since).days, 0) / 30)
        for student_id, groups, since in await viewer.session.exec(statement)
    }


async def _attendance(viewer: Viewer, when: _Moment, people: People) -> None:
    """How often they came in the last 30 days and in the 30 days before."""
    recent = Lesson.starts_at >= when.moment - MONTH
    came = LessonAttendance.status.in_(CAME)
    place = func.row_number().over(
        partition_by=LessonAttendance.student_id, order_by=Lesson.starts_at.desc()
    )
    marks = (
        select(
            LessonAttendance.student_id,
            recent.label("recent"),
            came.label("came"),
            LessonAttendance.grade,
            place.label("place"),
        )
        .join(Lesson, Lesson.id == LessonAttendance.lesson_id)
        .join(Enrollment, Enrollment.id == LessonAttendance.enrollment_id)
        .where(
            when.comes,
            Lesson.deleted_at.is_(None),
            Lesson.starts_at >= when.moment - 2 * MONTH,
            Lesson.starts_at < when.moment,
            *viewer.visible(Lesson),
        )
        .subquery("marks")
    )
    of = marks.c
    statement = select(
        of.student_id,
        func.count().filter(of.recent),
        func.count().filter(and_(of.recent, of.came)),
        func.count().filter(~of.recent),
        func.count().filter(and_(~of.recent, of.came)),
        func.coalesce(func.min(of.place).filter(of.came), func.count() + 1) - 1,
        func.avg(of.grade).filter(of.recent),
        func.count(of.grade).filter(of.recent),
    ).group_by(of.student_id)
    for row in await viewer.session.exec(statement):
        student_id, marks_now, here, marks_before, here_before, missed, *rest = row
        grade, grades = rest
        one = people.get(student_id)
        if one is None:
            continue
        one.missed = missed
        if marks_now >= ENOUGH:
            one.share = round(Decimal(here * 100) / marks_now)
        if marks_before >= ENOUGH:
            one.share_before = round(Decimal(here_before * 100) / marks_before)
        if grades >= ENOUGH:
            one.grade = grade


async def _debts(viewer: Viewer, when: _Moment, people: People) -> None:
    paid_lately = select(Payment.student_id).where(
        Payment.kind == PaymentKind.PAYMENT,
        Payment.status == PaymentStatus.APPROVED,
        Payment.paid_at >= when.moment - MONTH,
        Payment.paid_at < when.moment,
    )
    balance = func.sum(LedgerEntry.amount)
    statement = (
        select(LedgerEntry.student_id, -balance)
        .where(LedgerEntry.student_id.not_in(paid_lately))
        .group_by(LedgerEntry.student_id)
        .having(balance < ZERO, func.min(LedgerEntry.occurred_on) < when.month_ago)
    )
    if not when.is_now:
        statement = statement.where(LedgerEntry.occurred_on <= when.day)
    # Whoever keeps to an agreement is not somebody who has stopped paying.
    plans = await read_plans(viewer.session) if when.is_now else {}
    kept = {key for key, plan in plans.items() if plan.state is InstalmentState.KEPT}
    for student_id, debt in await viewer.session.exec(statement):
        if student_id in people and student_id not in kept:
            people[student_id].debt = debt


async def _homework(viewer: Viewer, when: _Moment, people: People) -> None:
    statement = (
        select(HomeworkMark.student_id, func.count())
        .join(Homework, Homework.id == HomeworkMark.homework_id)
        .join(Lesson, Lesson.id == Homework.lesson_id)
        .where(
            HomeworkMark.status == HomeworkStatus.MISSED,
            Homework.deleted_at.is_(None),
            Lesson.deleted_at.is_(None),
            Lesson.starts_at >= when.moment - MONTH,
            Lesson.starts_at < when.moment,
            *viewer.visible(Lesson),
        )
        .group_by(HomeworkMark.student_id)
    )
    for student_id, missed in await viewer.session.exec(statement):
        if student_id in people:
            people[student_id].homework_missed = missed


async def _breaks(viewer: Viewer, when: _Moment, people: People) -> None:
    statement = (
        select(Enrollment.student_id, func.min(Freeze.starts_on))
        .join(Freeze, Freeze.enrollment_id == Enrollment.id)
        .where(when.rests, when.frozen(), *viewer.visible(Enrollment))
        .group_by(Enrollment.student_id)
    )
    for student_id, since in await viewer.session.exec(statement):
        if student_id in people:
            people[student_id].frozen_days = (when.day - since).days
