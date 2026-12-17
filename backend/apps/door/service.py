"""Who has come: students to a lesson, staff to work."""

import secrets
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import joinedload
from sqlmodel import or_, select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.auth.models import Membership
from apps.auth.tenancy import Tenant
from apps.branch.models import Branch
from apps.centre.models import Centre
from apps.crud import one_at_a_time, save
from apps.door.models import Arrival, Door
from apps.enrollment.freezing import in_group_on
from apps.enrollment.models import Enrollment
from apps.hr.models import StaffAttendance, WorkHours
from apps.lessons.models import Lesson
from apps.student.models import Guardian, Student, StudentGuardian
from apps.types import AttendanceStatus, LessonStatus, Weekday
from apps.users.models import User

BEFORE = timedelta(hours=1)  # so early people come to a lesson
LATE_AFTER = timedelta(minutes=10)
# Scanned twice by mistake, or going home already?
STAYS = timedelta(minutes=30)


# --- the screen -----------------------------------------------------------


async def get_door(tenant: Tenant, branch: Branch) -> Door | None:
    statement = select(Door).where(Door.branch_id == branch.id)
    return (await tenant.session.exec(statement)).first()


async def open_door(tenant: Tenant, branch: Branch) -> Door:
    """A new link. The old one stops working."""
    await one_at_a_time(tenant.session, f"door {branch.id}")
    door = await get_door(tenant, branch) or Door(branch_id=branch.id, secret="")
    door.secret = secrets.token_urlsafe(18)
    await save(tenant.session, door)
    return door


async def close_door(tenant: Tenant, branch: Branch) -> None:
    if door := await get_door(tenant, branch):
        await tenant.session.delete(door)
        await save(tenant.session)


async def find_branch(
    session: AsyncSession, *, key: str | None = None, branch_id: uuid.UUID | None = None
) -> tuple[Branch, Centre] | None:
    """The session is not bound to a centre. A closed screen lets nobody in."""
    statement = (
        select(Branch, Centre)
        .join(Door, Door.branch_id == Branch.id)
        .join(Centre, Centre.id == Branch.centre_id)
        .where(Centre.is_active)
        .where(Door.secret == key if key is not None else Branch.id == branch_id)
    )
    return (await session.exec(statement)).first()


# --- students -------------------------------------------------------------


@dataclass(frozen=True)
class Came:
    """`lesson` is empty if there is none now."""

    student: Student
    lesson: Lesson | None = None


async def students_of(session: AsyncSession, phone_number: str) -> Sequence[Student]:
    """The person with this number, and their children."""
    children = (
        select(StudentGuardian.student_id)
        .join(Guardian, Guardian.id == StudentGuardian.guardian_id)
        .where(Guardian.phone_number == phone_number)
    )
    statement = (
        select(Student)
        .where(or_(Student.phone_number == phone_number, Student.id.in_(children)))
        .order_by(Student.first_name, Student.id)
    )
    return (await session.exec(statement)).all()


async def student_with(session: AsyncSession, code: str) -> Student | None:
    statement = select(Student).where(Student.code == code.strip().upper())
    return (await session.exec(statement)).first()


async def let_in(session: AsyncSession, students: Iterable[Student]) -> list[Came]:
    """To the lesson that is now or begins soon. Does not commit."""
    by_id = {student.id: student for student in students}
    now = clock.now()
    statement = (
        select(Enrollment.student_id, Lesson)
        .join(Lesson, Lesson.group_id == Enrollment.group_id)
        .where(
            Enrollment.student_id.in_(by_id),
            in_group_on(clock.today()),
            Lesson.starts_at <= now + BEFORE,
            Lesson.ends_at > now,
            Lesson.status != LessonStatus.CANCELLED,
        )
        .options(joinedload(Lesson.group))
        .order_by(Lesson.starts_at, Lesson.id)
    )
    lessons: dict[uuid.UUID, Lesson] = {}
    for student_id, lesson in await session.exec(statement):
        lessons.setdefault(student_id, lesson)
    if lessons:
        rows = [
            Arrival(
                centre_id=session.info["scope"].centre_id,
                lesson_id=lesson.id,
                student_id=student_id,
            ).model_dump()
            for student_id, lesson in lessons.items()
        ]
        # The first time counts.
        await session.exec(insert(Arrival).values(rows).on_conflict_do_nothing())
    return [Came(student, lessons.get(id_)) for id_, student in by_id.items()]


async def get_arrivals(
    session: AsyncSession, lesson: Lesson
) -> dict[uuid.UUID, datetime]:
    statement = select(Arrival.student_id, Arrival.created_at).where(
        Arrival.lesson_id == lesson.id
    )
    return dict((await session.exec(statement)).all())


def suggest(lesson: Lesson, arrived_at: datetime | None) -> AttendanceStatus | None:
    """What the teacher most likely wants to mark."""
    if arrived_at is None:
        return None
    is_late = arrived_at > lesson.starts_at + LATE_AFTER
    return AttendanceStatus.LATE if is_late else AttendanceStatus.PRESENT


# --- staff ----------------------------------------------------------------


async def clock_in(session: AsyncSession, phone_number: str) -> StaffAttendance | None:
    """The first time they have come, later they go home. Does not commit."""
    statement = (
        select(Membership.id)
        .join(User, User.id == Membership.user_id)
        .where(User.phone_number == phone_number, Membership.is_active, User.is_active)
    )
    member_id = (await session.exec(statement)).first()
    if member_id is None:
        return None
    await one_at_a_time(session, f"clock in {member_id}")
    now, today = clock.now(), clock.today()
    statement = select(StaffAttendance).where(
        StaffAttendance.membership_id == member_id, StaffAttendance.day == today
    )
    row = (await session.exec(statement)).first()
    if row is None:
        row = StaffAttendance(membership_id=member_id, day=today, status="present")
    if row.check_in is None:
        row.check_in, row.check_out = now, None
        is_late = await _is_late(session, member_id, now)
        row.status = AttendanceStatus.LATE if is_late else AttendanceStatus.PRESENT
    elif now - row.check_in >= STAYS:
        row.check_out = now
    await save(session, row, commit=False)
    return row


async def _is_late(session: AsyncSession, member_id: uuid.UUID, now: datetime) -> bool:
    """By the working hours of the day. Without them: has a lesson begun already?"""
    weekday = list(Weekday)[clock.today().weekday()]
    hours = select(WorkHours.start_time).where(
        WorkHours.membership_id == member_id, WorkHours.weekday == weekday
    )
    if start := (await session.exec(hours)).first():
        return now > clock.at(clock.today(), start) + LATE_AFTER
    teaches = select(Lesson.id).where(
        or_(
            Lesson.substitute_teacher_id == member_id,
            (Lesson.teacher_id == member_id) & Lesson.substitute_teacher_id.is_(None),
        ),
        Lesson.starts_at >= clock.at(clock.today()),
        Lesson.starts_at < now - LATE_AFTER,
        Lesson.status != LessonStatus.CANCELLED,
    )
    return (await session.exec(teaches.limit(1))).first() is not None
