"""Reads what other programs are shown: one by one for webhooks, in lists for the API."""

import uuid
from collections.abc import Callable
from datetime import time
from typing import Any

from sqlalchemy import Select
from sqlalchemy.orm import joinedload, selectinload
from sqlmodel import SQLModel, func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.auth.models import Membership
from apps.auth.permissions import Permission
from apps.enrollment.models import Enrollment
from apps.group.models import Group, GroupTeacher, GroupTime
from apps.group.service import TAKES_PLACE
from apps.lessons.models import Lesson, LessonAttendance
from apps.marketing.models import Lead
from apps.open.schemas import (
    OpenEnrollment,
    OpenGroup,
    OpenLead,
    OpenLesson,
    OpenPayment,
    OpenStudent,
)
from apps.payments.billing import balance_of
from apps.payments.models import Payment
from apps.schemas import Output
from apps.student.models import Guardian, Student, StudentGuardian

Allowed = frozenset[str]


def _may(allowed: Allowed, permission: Permission) -> bool:
    return permission.value in allowed


def _clock(value: time) -> str:
    return value.strftime("%H:%M")


# --- students -------------------------------------------------------------


def students() -> Select:
    return select(Student).options(joinedload(Student.branch))


async def show_students(
    session: AsyncSession, rows: list[Student], allowed: Allowed
) -> list[OpenStudent]:
    ids = [row.id for row in rows]
    statement = (
        select(StudentGuardian, Guardian)
        .join(Guardian, Guardian.id == StudentGuardian.guardian_id)
        .where(StudentGuardian.student_id.in_(ids), Guardian.deleted_at.is_(None))
        .order_by(StudentGuardian.is_primary.desc(), Guardian.full_name)
    )
    guardians: dict[uuid.UUID, list[dict]] = {}
    for link, guardian in (await session.exec(statement)).all() if ids else ():
        guardians.setdefault(link.student_id, []).append(
            {
                "name": guardian.full_name,
                "phone_number": guardian.phone_number,
                "relation": link.relation,
                "is_primary": link.is_primary,
            }
        )
    balances: dict[uuid.UUID, Any] = {}
    if ids and _may(allowed, Permission.PAYMENTS_READ):
        money = select(Student.id, balance_of(Student.id)).where(Student.id.in_(ids))
        balances = dict((await session.exec(money)).all())
    return [
        OpenStudent.model_validate(
            {
                **row.model_dump(),
                "branch": row.branch,
                "guardians": guardians.get(row.id, []),
                "balance": balances.get(row.id),
            },
            from_attributes=True,
        )
        for row in rows
    ]


# --- groups and lessons ---------------------------------------------------


def groups() -> Select:
    return select(Group).options(
        joinedload(Group.branch),
        joinedload(Group.course),
        joinedload(Group.current_teacher)
        .joinedload(GroupTeacher.membership)
        .joinedload(Membership.user),
        selectinload(Group.times).joinedload(GroupTime.room),
    )


async def show_groups(
    session: AsyncSession, rows: list[Group], allowed: Allowed
) -> list[OpenGroup]:
    statement = (
        select(Enrollment.group_id, func.count())
        .where(
            Enrollment.group_id.in_([row.id for row in rows]),
            Enrollment.status.in_(TAKES_PLACE),
            Enrollment.deleted_at.is_(None),
        )
        .group_by(Enrollment.group_id)
    )
    counts = dict((await session.exec(statement)).all())
    today = clock.today()
    return [
        OpenGroup.model_validate(
            {
                **row.model_dump(),
                "branch": row.branch,
                "course": row.course,
                "teacher": (
                    row.current_teacher.membership.name if row.current_teacher else None
                ),
                "students": counts.get(row.id, 0),
                "times": [
                    {
                        "weekday": each.weekday,
                        "start_time": _clock(each.start_time),
                        "end_time": _clock(each.end_time),
                        "room": each.room.name if each.room else None,
                    }
                    for each in row.times
                    if each.valid_to is None or each.valid_to >= today
                ],
            },
            from_attributes=True,
        )
        for row in rows
    ]


def lessons() -> Select:
    return select(Lesson).options(
        joinedload(Lesson.group),
        joinedload(Lesson.room),
        joinedload(Lesson.topic),
        joinedload(Lesson.teacher).joinedload(Membership.user),
        joinedload(Lesson.substitute_teacher).joinedload(Membership.user),
        selectinload(Lesson.attendance).joinedload(LessonAttendance.student),
    )


async def show_lessons(
    session: AsyncSession, rows: list[Lesson], allowed: Allowed
) -> list[OpenLesson]:
    sees_students = _may(allowed, Permission.STUDENTS_READ)
    found = []
    for row in rows:
        teacher = row.substitute_teacher or row.teacher
        told = {
            **row.model_dump(),
            "group": row.group,
            "room": row.room.name if row.room else None,
            "topic": row.topic.name if row.topic else None,
            "teacher": teacher.name if teacher else None,
            "attendance": row.attendance if sees_students else None,
        }
        found.append(OpenLesson.model_validate(told, from_attributes=True))
    return found


# --- the rest needs nothing but its relations -----------------------------


def enrollments() -> Select:
    return select(Enrollment).options(
        joinedload(Enrollment.student), joinedload(Enrollment.group)
    )


def payments() -> Select:
    return select(Payment).options(
        joinedload(Payment.student), joinedload(Payment.branch)
    )


def leads() -> Select:
    return select(Lead).options(
        joinedload(Lead.stage), joinedload(Lead.branch), joinedload(Lead.course)
    )


def _plain(schema: type[Output]) -> Callable:
    async def show(session: AsyncSession, rows: list, allowed: Allowed) -> list:
        return [schema.model_validate(row) for row in rows]

    return show


show_enrollments = _plain(OpenEnrollment)
show_payments = _plain(OpenPayment)
show_leads = _plain(OpenLead)

READERS: dict[type[SQLModel], tuple[Callable[[], Select], Callable]] = {
    Student: (students, show_students),
    Enrollment: (enrollments, show_enrollments),
    Payment: (payments, show_payments),
    Lead: (leads, show_leads),
    Lesson: (lessons, show_lessons),
}


async def read_one(
    session: AsyncSession, model: type[SQLModel], row_id: uuid.UUID, allowed: Allowed
) -> Output | None:
    find, show = READERS[model]
    row = (await session.exec(find().where(model.id == row_id))).first()
    return (await show(session, [row], allowed))[0] if row is not None else None
