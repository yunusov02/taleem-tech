"""Students who wait for a place. Enrolling them takes them off the list."""

import uuid

from sqlalchemy.orm import joinedload
from sqlmodel import or_, select, update
from sqlmodel.ext.asyncio.session import AsyncSession

from apps.auth.tenancy import Tenant
from apps.course.models import Course
from apps.crud import save
from apps.enrollment.models import Enrollment
from apps.errors import ApiError, ErrorCode
from apps.group.models import Group, WaitlistEntry
from apps.group.schedule import RUNNING
from apps.group.schemas import WaitlistInput
from apps.group.service import TAKES_PLACE
from apps.student.models import Student
from apps.types import WaitlistStatus

WITH_DETAILS = (
    joinedload(WaitlistEntry.student),
    joinedload(WaitlistEntry.group),
    joinedload(WaitlistEntry.course),
)


def interested_in(course_id: uuid.UUID) -> object:
    """Also those who wait for one particular group of the course."""
    groups = select(Group.id).where(Group.course_id == course_id)
    return or_(WaitlistEntry.course_id == course_id, WaitlistEntry.group_id.in_(groups))


async def add(tenant: Tenant, data: WaitlistInput) -> WaitlistEntry:
    await tenant.check((Student, data.student_id), (Course, data.course_id))
    if data.group_id is not None:
        group = await tenant.get(Group, data.group_id)
        if group.status not in RUNNING:
            raise ApiError(ErrorCode.GROUP_CLOSED)
        inside = select(Enrollment.id).where(
            Enrollment.student_id == data.student_id,
            Enrollment.group_id == group.id,
            Enrollment.status.in_(TAKES_PLACE),
        )
        if (await tenant.session.exec(inside)).first():
            raise ApiError(ErrorCode.ALREADY_IN_GROUP)

    waiting = select(WaitlistEntry.id).where(
        WaitlistEntry.student_id == data.student_id,
        WaitlistEntry.group_id == data.group_id,
        WaitlistEntry.course_id == data.course_id,
        WaitlistEntry.status == WaitlistStatus.WAITING,
    )
    if (await tenant.session.exec(waiting)).first():
        raise ApiError(ErrorCode.ALREADY_WAITING)
    entry = WaitlistEntry(**data.model_dump())
    await save(tenant.session, entry)
    return entry


async def got_a_place(
    session: AsyncSession, student_id: uuid.UUID, group: Group
) -> None:
    """Waiting for another group that is still open goes on: that one may suit better."""
    closed = select(Group.id).where(
        Group.course_id == group.course_id, Group.status.not_in(RUNNING)
    )
    await session.exec(
        update(WaitlistEntry)
        .where(
            WaitlistEntry.student_id == student_id,
            WaitlistEntry.status == WaitlistStatus.WAITING,
            WaitlistEntry.deleted_at.is_(None),
            or_(
                WaitlistEntry.group_id == group.id,
                WaitlistEntry.course_id == group.course_id,
                WaitlistEntry.group_id.in_(closed),
            ),
        )
        .values(status=WaitlistStatus.ENROLLED)
    )
