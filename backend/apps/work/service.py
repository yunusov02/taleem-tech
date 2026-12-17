"""Papers of the staff, days off and visits to lessons."""

from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import joinedload
from sqlmodel import func, select

from apps import clock
from apps.auth.models import Membership
from apps.auth.permissions import Permission
from apps.auth.tenancy import Tenant
from apps.crud import apply, one_at_a_time, save
from apps.errors import ApiError, ErrorCode
from apps.finance.pay import TEACHER
from apps.group.conflicts import check_lesson, lock_schedule
from apps.lessons.models import Lesson
from apps.types import LeaveStatus, LessonStatus
from apps.work.models import Observation, StaffDocument, StaffLeave
from apps.work.schemas import (
    DocumentInput,
    LeaveAnswer,
    LeaveFields,
    LeaveRead,
    ObservationFields,
    ObservationInput,
)

WITH_MEMBER = {
    model: joinedload(model.member).joinedload(Membership.user)
    for model in (StaffDocument, StaffLeave, Observation)
}
WITH_LESSON = (
    WITH_MEMBER[Observation],
    joinedload(Observation.observer).joinedload(Membership.user),
    joinedload(Observation.lesson).joinedload(Lesson.group),
)


async def create_document(tenant: Tenant, data: DocumentInput) -> StaffDocument:
    await tenant.check((Membership, data.staff_id))
    facts = data.model_dump(exclude={"staff_id"})
    document = StaffDocument(**facts, membership_id=data.staff_id)
    await save(tenant.session, document)
    return document


# --- days off -------------------------------------------------------------


def _lessons_meanwhile(leave: Any = StaffLeave) -> list[Any]:
    """Lessons of this person that still wait for somebody else to give them."""
    first = func.timezone(clock.TIMEZONE.key, Lesson.starts_at)
    return [
        TEACHER == leave.membership_id,
        func.date(first).between(leave.starts_on, leave.ends_on),
        Lesson.status == LessonStatus.PLANNED,
        Lesson.deleted_at.is_(None),
    ]


async def read_leaves(tenant: Tenant, leaves: Iterable[StaffLeave]) -> list[LeaveRead]:
    """Needs WITH_MEMBER."""
    leaves = list(leaves)
    statement = (
        select(StaffLeave.id, func.count())
        .join(Lesson, TEACHER == StaffLeave.membership_id)
        .where(StaffLeave.id.in_([one.id for one in leaves]), *_lessons_meanwhile())
        .group_by(StaffLeave.id)
    )
    counts = dict((await tenant.session.exec(statement)).all()) if leaves else {}
    return [
        LeaveRead.model_validate(
            {**one.model_dump(), "member": one.member, "lessons": counts.get(one.id, 0)}
        )
        for one in leaves
    ]


async def ask_for_leave(
    tenant: Tenant, staff_id: Any, data: LeaveFields, *, is_approved: bool
) -> StaffLeave:
    await one_at_a_time(tenant.session, f"leave {staff_id}")
    overlap = select(StaffLeave.id).where(
        StaffLeave.membership_id == staff_id,
        StaffLeave.status != LeaveStatus.DECLINED,
        StaffLeave.starts_on <= data.ends_on,
        StaffLeave.ends_on >= data.starts_on,
    )
    if (await tenant.session.exec(overlap.limit(1))).first():
        raise ApiError(ErrorCode.LEAVE_TAKEN)
    facts = data.model_dump(include=set(LeaveFields.model_fields))
    leave = StaffLeave(**facts, membership_id=staff_id)
    if is_approved:
        _decide(tenant, leave, LeaveStatus.APPROVED)
    await save(tenant.session, leave)
    return leave


def _decide(tenant: Tenant, leave: StaffLeave, status: LeaveStatus) -> None:
    leave.status = status
    leave.decided_by_id, leave.decided_at = tenant.id, clock.now()


async def answer_leave(tenant: Tenant, leave: StaffLeave, data: LeaveAnswer) -> None:
    """Can be changed later: plans change."""
    if leave.membership_id == tenant.id and not tenant.can(Permission.SETTINGS_MANAGE):
        raise ApiError(ErrorCode.OWN_LEAVE)
    yes, no = LeaveStatus.APPROVED, LeaveStatus.DECLINED
    _decide(tenant, leave, yes if data.is_approved else no)
    leave.answer = data.answer
    await save(tenant.session, leave)


async def substitute(tenant: Tenant, leave: StaffLeave, staff_id: Any) -> int:
    """Gives the lessons of these days to a colleague. Returns how many they took.

    Where the colleague is busy, the lesson stays as it is.
    """
    await tenant.check((Membership, staff_id))
    if staff_id == leave.membership_id:
        raise ApiError(ErrorCode.OWN_SUBSTITUTE)
    await lock_schedule(tenant.session)
    statement = (
        tenant.select(Lesson)
        .where(*_lessons_meanwhile(leave))
        .order_by(Lesson.starts_at)
    )
    taken = 0
    for lesson in (await tenant.session.exec(statement)).all():
        before = lesson.substitute_teacher_id
        lesson.substitute_teacher_id = staff_id
        try:
            await check_lesson(tenant.session, lesson)
        except ApiError as error:
            if error.code is not ErrorCode.TIME_TAKEN:
                raise
            lesson.substitute_teacher_id = before
        else:
            # The next one is checked against this one too.
            await save(tenant.session, lesson, commit=False)
            taken += 1
    await save(tenant.session)
    return taken


# --- visits to lessons ----------------------------------------------------


def _average(scores: dict[str, int]) -> Decimal:
    return (Decimal(sum(scores.values())) / len(scores)).quantize(Decimal("0.01"))


async def create_observation(tenant: Tenant, data: ObservationInput) -> Observation:
    lesson = await tenant.get(Lesson, data.lesson_id)
    teacher_id = lesson.substitute_teacher_id or lesson.teacher_id
    if teacher_id is None or lesson.starts_at > clock.now():
        raise ApiError(ErrorCode.NOTHING_TO_OBSERVE)
    if teacher_id == tenant.id:
        raise ApiError(ErrorCode.OWN_LESSON)
    facts = data.model_dump()
    observation = Observation(
        **facts,
        membership_id=teacher_id,
        observer_id=tenant.id,
        average=_average(facts["scores"]),
    )
    await save(tenant.session, observation)
    return observation


async def update_observation(
    tenant: Tenant, observation: Observation, data: ObservationFields
) -> None:
    if observation.observer_id != tenant.id:
        raise ApiError(ErrorCode.NOT_YOUR_OBSERVATION)
    apply(observation, data)
    observation.average = _average(observation.scores)
    await save(tenant.session, observation)
