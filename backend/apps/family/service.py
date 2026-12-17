import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy.orm import joinedload
from sqlmodel import func, select

from apps import clock
from apps.auth.models import Membership
from apps.centre.service import get_settings
from apps.coins import service as coins
from apps.enrollment.freezing import in_group_on
from apps.enrollment.models import Enrollment
from apps.family.access import Family
from apps.homes.models import StudentHome
from apps.instalments.service import describe as describe_plan
from apps.instalments.state import read_plan
from apps.lessons.models import Lesson, LessonAttendance
from apps.online.models import PaymentProvider
from apps.payments.billing import get_balance
from apps.payments.models import LedgerEntry
from apps.payments.referral import describe

AHEAD = timedelta(days=14)
MARKS = 30
ENTRIES = 30


async def get_page(family: Family, student_id: uuid.UUID) -> dict[str, Any]:
    student = await family.enter(student_id)
    connected = select(PaymentProvider.id).where(PaymentProvider.is_active).limit(1)
    plan = await read_plan(family.session, student.id)
    return {
        "code": student.code,
        "invitation": await describe(family.session, student),
        "can_pay": (await family.session.exec(connected)).first() is not None,
        "balance": await get_balance(family.session, student.id),
        "instalments": plan and describe_plan(plan),
        "coins": await _coins(family, student.id),
        "asks_home": await _asks_home(family, student.id),
        "lessons": await _lessons(family, student.id),
        "marks": await _marks(family, student.id),
        "entries": await _entries(family, student.id),
    }


async def _coins(family: Family, student_id: uuid.UUID) -> int | None:
    if (await get_settings(family.session)).coins_per_lesson is None:
        return None
    return await coins.get_balance(family.session, student_id)


async def _asks_home(family: Family, student_id: uuid.UUID) -> bool:
    """Whoever has sent it can take it back, also when the centre stops asking."""
    if (await get_settings(family.session)).asks_home:
        return True
    sent = select(StudentHome.id).where(
        StudentHome.student_id == student_id, StudentHome.withdrawn_at.is_(None)
    )
    return (await family.session.exec(sent)).first() is not None


async def get_shop(family: Family, student_id: uuid.UUID) -> dict[str, Any]:
    student = await family.enter(student_id)
    await coins.check_used(family.session)
    return {
        "balance": await coins.get_balance(family.session, student.id),
        "prizes": await coins.get_shelf(family.session),
        "orders": await coins.get_orders(family.session, student.id),
        "entries": await coins.get_entries(family.session, student.id),
    }


async def _lessons(family: Family, student_id: uuid.UUID) -> list[dict[str, Any]]:
    """Also cancelled ones: a lesson that has just disappeared raises questions."""
    today = clock.at(clock.today())
    day = func.date(func.timezone(clock.TIMEZONE.key, Lesson.starts_at))
    studies = select(Enrollment.id).where(
        Enrollment.group_id == Lesson.group_id,
        Enrollment.student_id == student_id,
        in_group_on(day),
    )
    statement = (
        select(Lesson)
        .where(
            Lesson.starts_at >= today,
            Lesson.starts_at < today + AHEAD,
            studies.exists(),
        )
        .options(
            joinedload(Lesson.group),
            joinedload(Lesson.room),
            joinedload(Lesson.teacher).joinedload(Membership.user),
            joinedload(Lesson.substitute_teacher).joinedload(Membership.user),
        )
        .order_by(Lesson.starts_at, Lesson.id)
    )
    return [
        {
            "id": lesson.id,
            "group": lesson.group.name,
            "starts_at": lesson.starts_at,
            "ends_at": lesson.ends_at,
            "status": lesson.status,
            "room": lesson.room.name if lesson.room else None,
            "teacher": teacher.name if teacher else None,
        }
        for lesson in (await family.session.exec(statement)).all()
        for teacher in [lesson.substitute_teacher or lesson.teacher]
    ]


async def _marks(family: Family, student_id: uuid.UUID) -> list[dict[str, Any]]:
    statement = (
        select(LessonAttendance)
        .join(Lesson, Lesson.id == LessonAttendance.lesson_id)
        .where(LessonAttendance.student_id == student_id, Lesson.deleted_at.is_(None))
        .options(joinedload(LessonAttendance.lesson).joinedload(Lesson.group))
        .order_by(Lesson.starts_at.desc(), Lesson.id)
        .limit(MARKS)
    )
    return [
        {
            "lesson_id": row.lesson_id,
            "group": row.lesson.group.name,
            "starts_at": row.lesson.starts_at,
            "status": row.status,
            "grade": row.grade,
        }
        for row in (await family.session.exec(statement)).all()
    ]


async def _entries(family: Family, student_id: uuid.UUID) -> list[dict[str, Any]]:
    """Every lesson changes the charge of its month a little: one line is enough.

    A payment is a line of its own, and disappears together with its cancellation.
    """
    line = (
        LedgerEntry.kind,
        LedgerEntry.period,
        func.coalesce(LedgerEntry.group_id, LedgerEntry.reverses_id, LedgerEntry.id),
    )
    last = func.max(LedgerEntry.occurred_on)
    statement = (
        select(
            LedgerEntry.kind,
            LedgerEntry.period,
            func.sum(LedgerEntry.amount).label("amount"),
            last.label("day"),
        )
        .where(LedgerEntry.student_id == student_id)
        .group_by(*line)
        .having(func.sum(LedgerEntry.amount) != 0)
        .order_by(last.desc(), func.max(LedgerEntry.created_at).desc())
        .limit(ENTRIES)
    )
    return [dict(row._mapping) for row in await family.session.exec(statement)]
