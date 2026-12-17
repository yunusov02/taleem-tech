from datetime import date

from sqlmodel import select, update

from apps import clock
from apps.auth.tenancy import Tenant
from apps.crud import save
from apps.group.conflicts import lock_schedule
from apps.group.models import Group
from apps.lessons.models import Holiday, Lesson
from apps.lessons.planner import plan_group
from apps.lessons.schemas import HolidayInput
from apps.payments.billing import BILLED_AT, lock_group, settle
from apps.types import GroupStatus, LessonStatus, PriceType


async def _lock_groups(tenant: Tenant) -> None:
    """Nobody marks attendance in the meantime: a holiday concerns every group."""
    await lock_schedule(tenant.session)
    await tenant.session.exec(select(Group.id).order_by(Group.id).with_for_update())


async def _cancel_lessons(tenant: Tenant, holiday: Holiday) -> None:
    """Lessons that were held anyway stay held."""
    await tenant.session.exec(
        update(Lesson)
        .where(
            Lesson.status == LessonStatus.PLANNED,
            Lesson.deleted_at.is_(None),
            Lesson.starts_at >= clock.at(holiday.starts_on),
            Lesson.starts_at < clock.at(holiday.ends_on + clock.DAY),
        )
        .values(
            status=LessonStatus.CANCELLED,
            cancel_reason=holiday.name,
            holiday_id=holiday.id,
        )
    )


async def _restore_lessons(tenant: Tenant, holiday: Holiday) -> None:
    await tenant.session.exec(
        update(Lesson)
        .where(Lesson.holiday_id == holiday.id)
        .values(status=LessonStatus.PLANNED, cancel_reason=None, holiday_id=None)
    )


async def _recount(tenant: Tenant, first: date, last: date) -> None:
    """Fewer lessons in the month make each of them more expensive, and back."""
    first, last = clock.month_of(first), clock.month_of(last)
    charged = await tenant.session.exec(
        select(Lesson.group_id)
        .join(Group, Group.id == Lesson.group_id)
        .where(
            Lesson.status == LessonStatus.HELD,
            Group.price_type == PriceType.MONTHLY,
            BILLED_AT >= clock.at(first),
            BILLED_AT < clock.at(clock.next_month(last)),
        )
        .distinct()
    )
    for group_id in charged.all():
        group = await lock_group(tenant.session, group_id)
        month = first
        while month <= last:
            await settle(tenant.session, group, month, created_by_id=tenant.id)
            month = clock.next_month(month)


async def create_holiday(tenant: Tenant, data: HolidayInput) -> Holiday:
    await _lock_groups(tenant)
    holiday = Holiday(**data.model_dump())
    await save(tenant.session, holiday, commit=False)
    await _cancel_lessons(tenant, holiday)
    await _recount(tenant, holiday.starts_on, holiday.ends_on)
    await save(tenant.session)
    return holiday


async def delete_holiday(tenant: Tenant, holiday: Holiday) -> None:
    session = tenant.session
    await _lock_groups(tenant)
    await _restore_lessons(tenant, holiday)
    holiday.deleted_at = clock.now()
    await save(session, holiday, commit=False)

    # The same day may belong to another holiday too.
    others = select(Holiday).where(
        Holiday.starts_on <= holiday.ends_on, Holiday.ends_on >= holiday.starts_on
    )
    for other in (await session.exec(others)).all():
        await _cancel_lessons(tenant, other)

    # Lessons that had never been planned because of the holiday.
    groups = select(Group).where(Group.status == GroupStatus.ACTIVE).order_by(Group.id)
    for group in (await session.exec(groups)).all():
        await plan_group(session, group)
    await _recount(tenant, holiday.starts_on, holiday.ends_on)
    await save(session)
