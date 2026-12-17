"""Students who may leave soon, and why we think so.

Simple rules that a person can check, each with its points. The list is for those who
call: what they have talked about is written down, and then the student is left in
peace for a while.
"""

import uuid
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import and_
from sqlalchemy.orm import joinedload
from sqlmodel import func, select

from apps import clock
from apps.analytics.models import StudentContact
from apps.auth.models import Membership
from apps.auth.permissions import Permission
from apps.auth.tenancy import Tenant
from apps.crud import save
from apps.enrollment.models import Enrollment, Freeze
from apps.finance.report import in_branch
from apps.group.models import Group
from apps.group.service import TAKES_PLACE
from apps.lessons.models import Lesson, LessonAttendance
from apps.payments.billing import ZERO
from apps.payments.models import LedgerEntry, Payment
from apps.student.models import Student
from apps.study.models import Homework, HomeworkMark
from apps.types import (
    AttendanceStatus,
    EnrollmentStatus,
    HomeworkStatus,
    PaymentKind,
    PaymentStatus,
    RiskReason,
)

CAME = (AttendanceStatus.PRESENT, AttendanceStatus.LATE)
MONTH = timedelta(days=30)
ENOUGH = 4  # marks: from fewer nothing follows
HIGH, MEDIUM = 50, 25
ROWS = 200

POINTS = {
    RiskReason.MISSED_ROW: 40,  # three lessons in a row or more
    RiskReason.MISSED_TWO: 20,
    RiskReason.LOW_ATTENDANCE: 25,  # under 60% in a month
    RiskReason.ATTENDANCE_FELL: 15,  # by a quarter or more
    RiskReason.DEBT: 25,  # and has paid nothing for a month
    RiskReason.LOW_GRADES: 10,  # under 3 on average
    RiskReason.NO_HOMEWORK: 10,  # three or more not done in a month
    RiskReason.FROZEN_LONG: 25,  # for more than a month
}
LOW_ATTENDANCE, FELL_BY, LOW_GRADE, NOT_DONE = 60, 25, 3, 3

Reasons = dict[uuid.UUID, dict[RiskReason, Decimal]]


async def _studying(tenant: Tenant) -> dict[uuid.UUID, tuple[Student, list[str]]]:
    statement = (
        tenant.select(Student, Group.name)
        .join(Enrollment, Enrollment.student_id == Student.id)
        .join(Group, Group.id == Enrollment.group_id)
        .where(
            Enrollment.deleted_at.is_(None),
            Enrollment.status.in_(TAKES_PLACE),
            *tenant.visible(Enrollment),
        )
        .order_by(Group.name)
    )
    people: dict[uuid.UUID, tuple[Student, list[str]]] = {}
    for student, group in await tenant.session.exec(statement):
        people.setdefault(student.id, (student, []))[1].append(group)
    return people


async def _attendance(tenant: Tenant, reasons: Reasons) -> None:
    """How often they came in the last 30 days and in the 30 days before."""
    now = clock.now()
    recent = Lesson.starts_at >= now - MONTH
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
            Enrollment.status == EnrollmentStatus.ACTIVE,
            Enrollment.deleted_at.is_(None),
            Lesson.deleted_at.is_(None),
            Lesson.starts_at >= now - 2 * MONTH,
            *tenant.visible(Lesson),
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
    for row in await tenant.session.exec(statement):
        student_id, marked, here, marked_before, here_before, missed, grade, grades = (
            row
        )
        found = reasons[student_id]
        if missed >= 3:
            found[RiskReason.MISSED_ROW] = Decimal(missed)
        elif missed == 2:
            found[RiskReason.MISSED_TWO] = Decimal(missed)
        if marked >= ENOUGH:
            share = round(Decimal(here * 100) / marked)
            if share < LOW_ATTENDANCE:
                found[RiskReason.LOW_ATTENDANCE] = Decimal(share)
            elif marked_before >= ENOUGH:
                fell = round(Decimal(here_before * 100) / marked_before) - share
                if fell >= FELL_BY:
                    found[RiskReason.ATTENDANCE_FELL] = Decimal(fell)
        if grades >= ENOUGH and grade < LOW_GRADE:
            found[RiskReason.LOW_GRADES] = round(grade, 1)


async def _debts(tenant: Tenant, reasons: Reasons) -> None:
    paid_lately = select(Payment.student_id).where(
        Payment.kind == PaymentKind.PAYMENT,
        Payment.status == PaymentStatus.APPROVED,
        Payment.paid_at >= clock.now() - MONTH,
    )
    balance = func.sum(LedgerEntry.amount)
    statement = (
        select(LedgerEntry.student_id, -balance)
        .where(LedgerEntry.student_id.not_in(paid_lately))
        .group_by(LedgerEntry.student_id)
        .having(balance < ZERO, func.min(LedgerEntry.occurred_on) < _month_ago())
    )
    for student_id, debt in await tenant.session.exec(statement):
        reasons[student_id][RiskReason.DEBT] = debt


def _month_ago() -> date:
    return clock.today() - MONTH


async def _homework(tenant: Tenant, reasons: Reasons) -> None:
    number = func.count()
    statement = (
        select(HomeworkMark.student_id, number)
        .join(Homework, Homework.id == HomeworkMark.homework_id)
        .join(Lesson, Lesson.id == Homework.lesson_id)
        .where(
            HomeworkMark.status == HomeworkStatus.MISSED,
            Homework.deleted_at.is_(None),
            Lesson.deleted_at.is_(None),
            Lesson.starts_at >= clock.now() - MONTH,
            *tenant.visible(Lesson),
        )
        .group_by(HomeworkMark.student_id)
        .having(number >= NOT_DONE)
    )
    for student_id, missed in await tenant.session.exec(statement):
        reasons[student_id][RiskReason.NO_HOMEWORK] = Decimal(missed)


async def _frozen(tenant: Tenant, reasons: Reasons) -> None:
    statement = (
        select(Enrollment.student_id, func.min(Freeze.starts_on))
        .join(Freeze, Freeze.enrollment_id == Enrollment.id)
        .where(
            Enrollment.status == EnrollmentStatus.FROZEN,
            Enrollment.deleted_at.is_(None),
            Freeze.deleted_at.is_(None),
            Freeze.starts_on < _month_ago(),
            (Freeze.ends_on.is_(None)) | (Freeze.ends_on >= clock.today()),
            *tenant.visible(Enrollment),
        )
        .group_by(Enrollment.student_id)
    )
    for student_id, since in await tenant.session.exec(statement):
        days = (clock.today() - since).days
        reasons[student_id][RiskReason.FROZEN_LONG] = Decimal(days)


async def _contacts(tenant: Tenant) -> dict[uuid.UUID, StudentContact]:
    """The last talk with each of them."""
    statement = (
        select(StudentContact)
        .distinct(StudentContact.student_id)
        .where(StudentContact.created_at >= clock.now() - 3 * MONTH)
        .options(joinedload(StudentContact.created_by).joinedload(Membership.user))
        .order_by(StudentContact.student_id, StudentContact.created_at.desc())
    )
    return {row.student_id: row for row in await tenant.session.exec(statement)}


async def get_risks(
    tenant: Tenant, branch_id: uuid.UUID | None, *, with_quiet: bool
) -> dict[str, Any]:
    tenant = await in_branch(tenant, branch_id)
    people = await _studying(tenant)
    reasons: Reasons = defaultdict(dict)
    await _attendance(tenant, reasons)
    if tenant.can(Permission.PAYMENTS_READ):
        await _debts(tenant, reasons)
    await _homework(tenant, reasons)
    await _frozen(tenant, reasons)
    contacts = await _contacts(tenant)

    rows = []
    for student_id, (student, groups) in people.items():
        found = reasons.get(student_id, {})
        points = sum(POINTS[reason] for reason in found)
        if points < MEDIUM:
            continue
        contact = contacts.get(student_id)
        is_quiet = contact is not None and contact.quiet_until > clock.today()
        rows.append(
            {
                "student": student,
                "phone": student.phone_number,
                "groups": groups,
                "points": points,
                "is_high": points >= HIGH,
                "is_quiet": is_quiet,
                "reasons": [
                    {"reason": reason, "value": value}
                    for reason, value in sorted(
                        found.items(), key=lambda item: -POINTS[item[0]]
                    )
                ],
                "contact": contact,
            }
        )
    rows.sort(key=lambda row: (-row["points"], row["student"].name))
    shown = [row for row in rows if with_quiet or not row["is_quiet"]]
    return {
        "studying": len(people),
        "high": sum(row["is_high"] for row in rows),
        "medium": sum(not row["is_high"] for row in rows),
        "quiet": sum(row["is_quiet"] for row in rows),
        "students": shown[:ROWS],
    }


async def add_contact(
    tenant: Tenant, student: Student, note: str, quiet_until: date
) -> None:
    contact = StudentContact(
        student_id=student.id,
        note=note,
        quiet_until=quiet_until,
        created_by_id=tenant.id,
    )
    await save(tenant.session, contact)
