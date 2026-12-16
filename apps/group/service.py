import uuid
from datetime import date
from typing import Any

from sqlalchemy.orm import joinedload, selectinload
from sqlmodel import func, select, update

from apps import clock
from apps.auth.models import Membership
from apps.auth.tenancy import Tenant
from apps.branch.models import Branch
from apps.course.models import Course
from apps.crud import apply, save
from apps.enrollment.models import Enrollment
from apps.errors import bad_request, conflict
from apps.group.models import Group, GroupTeacher, GroupTime
from apps.group.schedule import RUNNING, check_free
from apps.group.schemas import GroupInput, GroupTimeInput, GroupTimeUpdate, GroupUpdate
from apps.lessons.models import Lesson
from apps.payments.billing import lock_group
from apps.payments.models import LedgerEntry
from apps.room.models import Room
from apps.types import EnrollmentStatus, LessonStatus

# Everything GroupRead shows, in the same query.
WITH_DETAILS = (
    joinedload(Group.branch),
    joinedload(Group.course),
    joinedload(Group.current_teacher)
    .joinedload(GroupTeacher.membership)
    .joinedload(Membership.user),
)
WITH_TIMES = selectinload(Group.times).joinedload(GroupTime.room)

TAKES_PLACE = (EnrollmentStatus.ACTIVE, EnrollmentStatus.FROZEN)


async def count_students(tenant: Tenant, group_id: uuid.UUID) -> int:
    """Places taken. A frozen student keeps their place."""
    statement = select(func.count(Enrollment.id)).where(
        Enrollment.group_id == group_id,
        Enrollment.status.in_(TAKES_PLACE),
        Enrollment.deleted_at.is_(None),
    )
    return (await tenant.session.exec(statement)).one()


async def _has_lessons(tenant: Tenant, group_id: uuid.UUID) -> bool:
    statement = select(Lesson.id).where(Lesson.group_id == group_id).limit(1)
    return (await tenant.session.exec(statement)).first() is not None


async def _get_room(
    tenant: Tenant, group: Group, room_id: uuid.UUID | None
) -> Room | None:
    if room_id is None:
        return None
    room = await tenant.get(Room, room_id)
    if room.branch_id != group.branch_id:
        raise bad_request("The room is in another branch")
    return room


def _check_dates(group: Group) -> None:
    if group.started_on and group.ends_on and group.ends_on < group.started_on:
        raise bad_request("`ends_on` is earlier than `started_on`")


async def create_group(tenant: Tenant, data: GroupInput) -> Group:
    course = await tenant.get(Course, data.course_id)
    await tenant.check((Branch, data.branch_id), (Membership, data.teacher_id))

    group = Group(
        **data.model_dump(exclude={"teacher_id", "times"}), created_by_id=tenant.id
    )
    if group.price is None:
        group.price = course.price
    if group.price_type is None:
        group.price_type = course.price_type
    if group.lessons_total is None:
        group.lessons_total = course.lessons_count
    _check_dates(group)
    await save(tenant.session, group, commit=False)

    if data.teacher_id is not None:
        since = min(group.started_on or clock.today(), clock.today())
        tenant.session.add(
            GroupTeacher(
                group_id=group.id, membership_id=data.teacher_id, valid_from=since
            )
        )
    for time in data.times:
        await add_time(tenant, group, time)
    await save(tenant.session)
    return group


async def update_group(tenant: Tenant, group: Group, data: GroupUpdate) -> Group:
    await tenant.check((Course, data.course_id))
    old_price_type = group.price_type
    apply(group, data)
    _check_dates(group)

    if group.price_type is not old_price_type:
        charged = select(LedgerEntry.id).where(LedgerEntry.group_id == group.id)
        if (await tenant.session.exec(charged.limit(1))).first():
            raise conflict("Students have already been charged: make a new group")
    if group.status not in RUNNING and await count_students(tenant, group.id):
        raise conflict("The group still has students")
    await save(tenant.session, group)
    return group


async def delete_group(tenant: Tenant, group: Group) -> None:
    """Only a group that was made by mistake. Others are completed or cancelled."""
    if await count_students(tenant, group.id) or await _has_lessons(tenant, group.id):
        raise conflict("The group has students or lessons")
    group.deleted_at = clock.now()
    await save(tenant.session, group)


async def set_teacher(
    tenant: Tenant, group_id: uuid.UUID, teacher_id: uuid.UUID, since: date | None
) -> None:
    """Lessons that have already been held keep the teacher who held them."""
    since = since or clock.today()
    if since > clock.today():
        raise bad_request("`since` cannot be in the future")
    await tenant.check((Membership, teacher_id))
    group = await lock_group(tenant.session, group_id)

    statement = select(GroupTeacher).where(
        GroupTeacher.group_id == group.id, GroupTeacher.valid_to.is_(None)
    )
    current = (await tenant.session.exec(statement)).first()
    if current is not None:
        if current.membership_id == teacher_id:
            return
        if since < current.valid_from:
            raise bad_request(
                "`since` is earlier than the start of the current teacher"
            )
        if since == current.valid_from:
            await tenant.session.delete(current)
        else:
            current.valid_to = since - clock.DAY
        # The index allows one open row, so the old one has to be closed first.
        await tenant.session.flush()

    tenant.session.add(
        GroupTeacher(group_id=group.id, membership_id=teacher_id, valid_from=since)
    )
    await tenant.session.exec(
        update(Lesson)
        .where(
            Lesson.group_id == group.id,
            Lesson.status == LessonStatus.PLANNED,
            Lesson.starts_at >= clock.at(since),
        )
        .values(teacher_id=teacher_id)
    )
    await save(tenant.session)


# --- schedule -------------------------------------------------------------


async def add_time(tenant: Tenant, group: Group, data: GroupTimeInput) -> GroupTime:
    """The caller commits."""
    time = GroupTime(group_id=group.id, **data.model_dump())
    time.room = await _get_room(tenant, group, data.room_id)
    # A lesson that is added later must not change the months before it.
    if await _has_lessons(tenant, group.id):
        time.valid_from = clock.today()
    await check_free(tenant.session, time)
    await save(tenant.session, time, commit=False)
    return time


async def change_time(
    tenant: Tenant, time: GroupTime, data: GroupTimeUpdate
) -> GroupTime:
    group = await tenant.get(Group, time.group_id)
    values: dict[str, Any] = data.model_dump(exclude_unset=True)
    new = GroupTimeInput(
        **{
            key: values.get(key, getattr(time, key))
            for key in GroupTimeInput.model_fields
        }
    )
    moved = any(
        getattr(new, key) != getattr(time, key)
        for key in ("weekday", "start_time", "end_time")
    )
    if moved and await _close_past(tenant, time):
        changed = GroupTime(
            group_id=group.id, **new.model_dump(), valid_from=clock.today()
        )
    else:
        changed = time
        for key, value in new.model_dump().items():
            setattr(changed, key, value)
    changed.room = await _get_room(tenant, group, new.room_id)

    with tenant.session.no_autoflush:
        await check_free(tenant.session, changed)
    await save(tenant.session, changed)
    return changed


async def remove_time(tenant: Tenant, time: GroupTime) -> None:
    if not await _close_past(tenant, time):
        time.deleted_at = clock.now()
    await save(tenant.session, time)


async def _close_past(tenant: Tenant, time: GroupTime) -> bool:
    """End a time that was used before today. False: it never was, change it freely."""
    today = clock.today()
    used = time.valid_from is None or time.valid_from < today
    if not used or not await _has_lessons(tenant, time.group_id):
        return False
    time.valid_to = today - clock.DAY
    await tenant.session.flush()
    return True
