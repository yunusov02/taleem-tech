"""People who come to the demo centre, get tired of it and leave."""

import random
import uuid
from collections.abc import Sequence

from sqlmodel import func, select

from apps import clock
from apps.analytics.risk import add_contact, get_risks
from apps.auth.tenancy import Tenant
from apps.enrollment.models import Enrollment
from apps.enrollment.schemas import EnrollmentInput, LeaveInput
from apps.enrollment.service import enroll, leave
from apps.group.models import Group
from apps.group.service import TAKES_PLACE
from apps.lessons.models import Lesson
from apps.marketing.models import Lead
from apps.marketing.schemas import TaskUpdate, TrialInput
from apps.marketing.tasks import set_trial, update_task
from apps.student.models import Student
from apps.types import EnrollmentStatus, LeftReason, LessonStatus

TALKS = (
    "Kasal ekan, dushanbadan keladi.",
    "Onasi bilan gaplashildi: maktabda imtihonlar ko'p, ikki haftadan keyin qaytadi.",
)


async def invite(tenant: Tenant, lead: Lead) -> None:
    """To a trial lesson: the next one in the branch. Most of them come."""
    statement = (
        select(Lesson.id)
        .join(Group, Group.id == Lesson.group_id)
        .where(
            Group.branch_id == lead.branch_id,
            Lesson.status == LessonStatus.PLANNED,
            Lesson.starts_at > clock.now(),
        )
        .order_by(Lesson.starts_at)
        .limit(1)
    )
    lesson_id = await tenant.session.scalar(statement)
    if lesson_id is None:
        return
    task = await set_trial(tenant, lead.id, TrialInput(lesson_id=lesson_id))
    if random.random() < 0.8:
        await update_task(tenant, task, TaskUpdate(is_done=True, result="Keldi"))


async def join(tenant: Tenant, student: Student, groups: Sequence) -> Group | None:
    """The first group of the branch that has a place."""
    taken = (
        select(func.count())
        .select_from(Enrollment)
        .where(
            Enrollment.group_id == Group.id,
            Enrollment.status.in_(TAKES_PLACE),
            Enrollment.deleted_at.is_(None),
        )
        .scalar_subquery()
    )
    statement = (
        select(Group)
        .where(
            Group.id.in_(groups),
            Group.branch_id == student.branch_id,
            taken < Group.max_students,
        )
        .order_by(taken, Group.name)
    )
    group = (await tenant.session.exec(statement)).first()
    if group is not None:
        place = EnrollmentInput(student_id=student.id, group_id=group.id)
        await enroll(tenant, place)
    return group


async def get_tired(tenant: Tenant, tired: set[uuid.UUID]) -> None:
    """One more student begins to miss lessons. Some of these soon leave."""
    statement = select(Enrollment).where(
        Enrollment.status == EnrollmentStatus.ACTIVE, Enrollment.deleted_at.is_(None)
    )
    places = (await tenant.session.exec(statement)).all()
    tired.add(random.choice(places).student_id)
    for place in places:
        if place.student_id in tired and random.random() < 0.25:
            reasons = [reason for reason in LeftReason if "group" not in reason.value]
            await leave(tenant, place, LeaveInput(reason=random.choice(reasons)))


async def talk(tenant: Tenant) -> None:
    """Somebody has already called two of those who may leave."""
    risky = (await get_risks(tenant, None, with_quiet=True))["students"]
    for row, note in zip(risky[-2:], TALKS, strict=False):
        until = clock.today() + 14 * clock.DAY
        await add_contact(tenant, row["student"], note, until)
