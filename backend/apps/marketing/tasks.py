"""What has to be done about a lead, and trial lessons."""

import uuid

from sqlalchemy.orm import joinedload
from sqlmodel import select, update
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.auth.models import Membership
from apps.auth.tenancy import Tenant
from apps.crud import apply, save
from apps.errors import ApiError, ErrorCode
from apps.lessons.models import Lesson
from apps.marketing.models import Lead, LeadTask
from apps.marketing.schemas import TaskInput, TaskUpdate, TrialInput
from apps.types import LeadTaskKind, LessonStatus

WITH_DETAILS = (
    joinedload(LeadTask.lead),
    joinedload(LeadTask.assigned_to).joinedload(Membership.user),
    joinedload(LeadTask.lesson).joinedload(Lesson.group),
)


async def create_task(tenant: Tenant, lead: Lead, data: TaskInput) -> LeadTask:
    """Left without a name, the task belongs to whoever takes care of the lead."""
    await tenant.check((Membership, data.assigned_to_id))
    task = LeadTask(**data.model_dump(), lead_id=lead.id)
    task.assigned_to_id = data.assigned_to_id or lead.assigned_to_id or tenant.id
    await save(tenant.session, task)
    return task


async def update_task(tenant: Tenant, task: LeadTask, data: TaskUpdate) -> None:
    await tenant.check((Membership, data.assigned_to_id))
    if data.due_at is not None and task.lesson_id is not None:
        raise ApiError(ErrorCode.TRIAL_FOLLOWS_LESSON)
    apply(task, data, exclude={"is_done"})
    if data.is_done is not None:
        task.done_at = (task.done_at or clock.now()) if data.is_done else None
    await save(tenant.session, task)


async def set_trial(tenant: Tenant, lead_id: uuid.UUID, data: TrialInput) -> LeadTask:
    """A lead waits for one trial lesson at a time: the next call changes it."""
    await tenant.check((Membership, data.assigned_to_id))
    lesson = await tenant.get(Lesson, data.lesson_id)
    if lesson.status is LessonStatus.CANCELLED:
        raise ApiError(ErrorCode.LESSON_CANCELLED)
    if clock.local_date(lesson.starts_at) < clock.today():
        raise ApiError(ErrorCode.IN_THE_PAST)

    lead = await tenant.get(Lead, lead_id, lock=True)
    waiting = select(LeadTask).where(
        LeadTask.lead_id == lead.id,
        LeadTask.kind == LeadTaskKind.TRIAL,
        LeadTask.done_at.is_(None),
    )
    trial = (await tenant.session.exec(waiting)).first()
    if trial is None:
        trial = LeadTask(
            lead_id=lead.id,
            kind=LeadTaskKind.TRIAL,
            assigned_to_id=lead.assigned_to_id or tenant.id,
            due_at=lesson.starts_at,
        )
    trial.lesson_id, trial.due_at = lesson.id, lesson.starts_at
    apply(trial, data, exclude={"lesson_id", "assigned_to_id"})
    if data.assigned_to_id is not None:
        trial.assigned_to_id = data.assigned_to_id
    await save(tenant.session, trial)
    return trial


async def get_guests(tenant: Tenant, lesson: Lesson) -> list[dict]:
    """Leads who come to look at this lesson. The teacher sees only the name."""
    statement = (
        select(LeadTask, Lead.name)
        .join(Lead, Lead.id == LeadTask.lead_id)
        .where(LeadTask.lesson_id == lesson.id, Lead.deleted_at.is_(None))
        .order_by(Lead.name)
    )
    return [
        {"name": name, "note": task.note}
        for task, name in await tenant.session.exec(statement)
    ]


async def follow_lesson(session: AsyncSession, lesson: Lesson) -> None:
    """The lesson has moved, so the guests come at the new time."""
    await session.exec(
        update(LeadTask)
        .where(LeadTask.lesson_id == lesson.id, LeadTask.done_at.is_(None))
        .values(due_at=lesson.starts_at)
    )
