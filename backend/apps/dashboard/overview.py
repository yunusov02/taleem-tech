"""The month of a centre on one screen of a phone, for its director.

It answers three questions: is this month better than the last one, which branch is
behind, and what has to be done by somebody right now.
"""

import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from itertools import accumulate
from typing import Any

from sqlalchemy import ColumnElement, Date, Integer, case, cast, extract
from sqlmodel import func, select

from apps import clock
from apps.auth.permissions import Permission
from apps.auth.tenancy import Tenant
from apps.branch.models import Branch
from apps.dashboard.service import read_numbers
from apps.enrollment.models import Enrollment
from apps.finance.report import in_branch
from apps.group.models import Group
from apps.group.service import TAKES_PLACE
from apps.lessons.models import Lesson, LessonAttendance
from apps.marketing.models import Lead, LeadStage, LeadTask
from apps.payments.billing import ZERO
from apps.payments.models import LedgerEntry, Payment
from apps.student.models import Student
from apps.types import (
    AttendanceStatus,
    EnrollmentStatus,
    GroupStatus,
    LeadStageKind,
    PaymentKind,
    PaymentStatus,
)

CAME = (AttendanceStatus.PRESENT, AttendanceStatus.LATE)
MISSED_IN_A_ROW = 3
LOOK_BACK = 45 * clock.DAY  # older marks say nothing about today
NEW_GROUP = 30 * clock.DAY  # it may still be filling up
ROWS = 10


def _local_day(moment: Any) -> ColumnElement[date]:
    return cast(func.timezone(clock.TIMEZONE.key, moment), Date)


async def get_overview(tenant: Tenant, branch_id: uuid.UUID | None) -> dict[str, Any]:
    tenant = await in_branch(tenant, branch_id)
    today = clock.today()
    this = clock.month_of(today)
    before = clock.month_of(this - clock.DAY)

    received = await _received(tenant, before)
    came = await _attendance(tenant, before, today)
    days = [this + n * clock.DAY for n in range((today - this).days + 1)]
    days_before = [before + n * clock.DAY for n in range((this - before).days)]
    until_now = days_before[: len(days)]

    def total(branch: uuid.UUID, of: Sequence[date]) -> Decimal:
        return sum((received[branch].get(day, ZERO) for day in of), ZERO)

    def added_up(of: Sequence[date]) -> list[Decimal]:
        by_day = [sum(rows.get(day, ZERO) for rows in received.values()) for day in of]
        return list(accumulate(by_day, initial=ZERO))[1:]

    branches = [
        {
            "branch": branch,
            "received": total(branch.id, days),
            "received_before": total(branch.id, until_now),
            "attendance": came[branch.id, this],
            "students": students,
            "debt": debt,
        }
        for branch, students, debt in await _branches(tenant)
    ]
    numbers = await read_numbers(tenant, leads={"forgotten": _forgotten(tenant)})
    return {
        "today": today,
        "received": added_up(days),
        "received_before": added_up(days_before),
        "attendance": _share(came, this),
        "attendance_before": _share(came, before),
        "branches": branches,
        **numbers,
        "missing": await _missing(tenant),
        "weak_groups": await _weak_groups(tenant),
    }


# --- money ----------------------------------------------------------------


async def _received(
    tenant: Tenant, since: date
) -> dict[uuid.UUID, dict[date, Decimal]]:
    """By branch and day, after refunds."""
    day = _local_day(Payment.paid_at).label("day")
    amount = case(
        (Payment.kind == PaymentKind.REFUND, -Payment.amount), else_=Payment.amount
    )
    statement = (
        select(Payment.branch_id, day, func.sum(amount))
        .where(
            Payment.status == PaymentStatus.APPROVED,
            Payment.paid_at >= clock.at(since),
            *tenant.visible(Payment),
        )
        .group_by(Payment.branch_id, day)
    )
    amounts: dict[uuid.UUID, dict[date, Decimal]] = defaultdict(dict)
    for branch_id, paid_on, paid in await tenant.session.exec(statement):
        amounts[branch_id][paid_on] = paid
    return amounts


async def _branches(tenant: Tenant) -> Sequence[tuple[Branch, int, Decimal]]:
    """With the number of their students and what these owe."""
    studying = select(Enrollment.student_id).where(
        Enrollment.deleted_at.is_(None), Enrollment.status.in_(TAKES_PLACE)
    )
    students = (
        select(func.count())
        .select_from(Student)
        .where(
            Student.branch_id == Branch.id,
            Student.deleted_at.is_(None),
            Student.id.in_(studying),
        )
        .scalar_subquery()
    )
    debts = (
        select(Student.branch_id, func.sum(LedgerEntry.amount).label("balance"))
        .join(Student, Student.id == LedgerEntry.student_id)
        .where(Student.deleted_at.is_(None))
        .group_by(Student.id)
        .having(func.sum(LedgerEntry.amount) < 0)
        .subquery()
    )
    debt = (
        select(func.coalesce(-func.sum(debts.c.balance), 0))
        .where(debts.c.branch_id == Branch.id)
        .scalar_subquery()
    )
    statement = tenant.select(Branch, students, debt).order_by(Branch.name, Branch.id)
    return (await tenant.session.exec(statement)).all()


# --- attendance -----------------------------------------------------------

Counts = dict[tuple[uuid.UUID, date], dict[str, int]]


async def _attendance(tenant: Tenant, since: date, today: date) -> Counts:
    """By branch and month; of the last month only as many days as have gone by."""
    day = _local_day(Lesson.starts_at)
    month = cast(func.date_trunc("month", day), Date).label("month")
    statement = (
        select(
            Group.branch_id,
            month,
            func.count(),
            func.count().filter(LessonAttendance.status.in_(CAME)),
        )
        .select_from(LessonAttendance)
        .join(Lesson, Lesson.id == LessonAttendance.lesson_id)
        .join(Group, Group.id == Lesson.group_id)
        .where(
            Lesson.starts_at >= clock.at(since),
            cast(extract("day", day), Integer) <= today.day,
            Lesson.deleted_at.is_(None),
            *tenant.visible(Lesson),
        )
        .group_by(Group.branch_id, month)
    )
    counts: Counts = defaultdict(lambda: {"came": 0, "marked": 0})
    for branch_id, period, marked, came in await tenant.session.exec(statement):
        counts[branch_id, period] = {"came": came, "marked": marked}
    return counts


def _share(counts: Counts, month: date) -> dict[str, int]:
    rows = [row for (_, period), row in counts.items() if period == month]
    return {key: sum(row[key] for row in rows) for key in ("came", "marked")}


# --- what needs somebody --------------------------------------------------


def _forgotten(tenant: Tenant) -> Any:
    """Open leads that nobody has planned to call."""
    opened = select(LeadStage.id).where(LeadStage.kind == LeadStageKind.OPEN)
    planned = select(LeadTask.lead_id).where(LeadTask.done_at.is_(None))
    return (
        select(func.count())
        .select_from(Lead)
        .where(
            Lead.deleted_at.is_(None),
            Lead.stage_id.in_(opened),
            Lead.id.not_in(planned),
            Lead.created_at < clock.now() - clock.DAY,
            *tenant.visible(Lead),
        )
        .scalar_subquery()
    )


async def _missing(tenant: Tenant) -> list[dict[str, Any]]:
    """Students who have missed their last lessons: they are about to leave."""
    if not tenant.can(Permission.STUDENTS_READ):
        return []
    order = func.row_number().over(
        partition_by=LessonAttendance.enrollment_id, order_by=Lesson.starts_at.desc()
    )
    last = (
        select(
            LessonAttendance.student_id,
            Lesson.group_id,
            Lesson.starts_at,
            LessonAttendance.status,
            order.label("place"),
        )
        .join(Lesson, Lesson.id == LessonAttendance.lesson_id)
        .join(Enrollment, Enrollment.id == LessonAttendance.enrollment_id)
        .where(
            Enrollment.status == EnrollmentStatus.ACTIVE,
            Lesson.deleted_at.is_(None),
            Lesson.starts_at >= clock.now() - LOOK_BACK,
        )
        .subquery()
    )
    missed = (
        select(
            last.c.student_id,
            last.c.group_id,
            func.max(last.c.starts_at).label("missed_at"),
        )
        .where(last.c.place <= MISSED_IN_A_ROW, last.c.status.not_in(CAME))
        .group_by(last.c.student_id, last.c.group_id)
        .having(func.count() == MISSED_IN_A_ROW)
        .subquery()
    )
    statement = (
        tenant.select(Student, Group)
        .join(missed, missed.c.student_id == Student.id)
        .join(Group, Group.id == missed.c.group_id)
        .order_by(missed.c.missed_at.desc(), Student.id)
        .limit(ROWS)
    )
    return [
        {"student": student, "group": group}
        for student, group in (await tenant.session.exec(statement)).all()
    ]


async def _weak_groups(tenant: Tenant) -> list[dict[str, Any]]:
    """Less than half full, though they began long ago. The emptiest first."""
    if not tenant.can(Permission.GROUPS_READ):
        return []
    students = (
        select(func.count())
        .select_from(Enrollment)
        .where(
            Enrollment.group_id == Group.id,
            Enrollment.deleted_at.is_(None),
            Enrollment.status.in_(TAKES_PLACE),
        )
        .scalar_subquery()
    )
    statement = (
        tenant.select(Group, students)
        .where(
            Group.status == GroupStatus.ACTIVE,
            Group.max_students.is_not(None),
            Group.started_on < clock.today() - NEW_GROUP,
            students * 2 < Group.max_students,
        )
        .order_by(students, Group.name, Group.id)
        .limit(ROWS)
    )
    return [
        {"group": group, "students": count, "places": group.max_students}
        for group, count in (await tenant.session.exec(statement)).all()
    ]
