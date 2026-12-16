from datetime import date

from sqlalchemy import or_
from sqlmodel import select

from apps import clock
from apps.auth.permissions import Permission
from apps.auth.tenancy import Tenant
from apps.crud import save
from apps.enrollment.models import Discount, Enrollment
from apps.enrollment.schemas import (
    DiscountInput,
    EnrollmentInput,
    EnrollmentUpdate,
    LeaveInput,
    TransferInput,
)
from apps.errors import ApiError, ErrorCode
from apps.group.models import Group
from apps.group.schedule import RUNNING
from apps.group.service import TAKES_PLACE, count_students
from apps.group.waitlist import got_a_place
from apps.lessons.models import Lesson, LessonAttendance
from apps.payments.billing import lock_group, reprice
from apps.student.models import Student
from apps.types import DiscountKind, EnrollmentStatus, StudentStatus


async def enroll(
    tenant: Tenant, data: EnrollmentInput, *, commit: bool = True
) -> Enrollment:
    if data.price is not None:
        tenant.require(Permission.PRICES_MANAGE)
    student = await tenant.get(Student, data.student_id)
    # The lock keeps two people from taking the last place at the same time.
    group = await tenant.get(Group, data.group_id, lock=True)
    joined_on = data.joined_on or clock.today()

    if group.status not in RUNNING:
        raise ApiError(ErrorCode.GROUP_CLOSED)
    if group.max_students is not None:
        if await count_students(tenant, group.id) >= group.max_students:
            raise ApiError(ErrorCode.GROUP_FULL)

    earlier = select(Enrollment).where(
        Enrollment.student_id == student.id, Enrollment.group_id == group.id
    )
    for enrollment in (await tenant.session.exec(earlier)).all():
        if enrollment.status in TAKES_PLACE:
            raise ApiError(ErrorCode.ALREADY_IN_GROUP)
        if enrollment.left_on is not None and enrollment.left_on >= joined_on:
            raise ApiError(ErrorCode.WAS_IN_GROUP, day=enrollment.left_on)

    if student.status in (StudentStatus.LEFT, StudentStatus.GRADUATED):
        student.status = StudentStatus.ACTIVE
    enrollment = Enrollment(
        student_id=student.id,
        group_id=group.id,
        joined_on=joined_on,
        price=data.price,
        created_by_id=tenant.id,
    )
    await got_a_place(tenant.session, student.id, group)
    await save(tenant.session, enrollment, commit=commit)
    return enrollment


def _require_current(enrollment: Enrollment) -> None:
    if enrollment.status not in TAKES_PLACE:
        raise ApiError(ErrorCode.NOT_IN_GROUP)


async def update(
    tenant: Tenant, enrollment: Enrollment, data: EnrollmentUpdate
) -> None:
    _require_current(enrollment)
    if "price" in data.model_fields_set:
        tenant.require(Permission.PRICES_MANAGE)
        enrollment.price = data.price
    if data.status is not None:
        enrollment.status = data.status
    await save(tenant.session, enrollment)


async def _marked_after(tenant: Tenant, enrollment: Enrollment, day: date) -> bool:
    statement = (
        select(LessonAttendance.id)
        .join(Lesson, Lesson.id == LessonAttendance.lesson_id)
        .where(
            LessonAttendance.enrollment_id == enrollment.id,
            Lesson.starts_at >= clock.at(day + clock.DAY),
        )
        .limit(1)
    )
    return (await tenant.session.exec(statement)).first() is not None


async def transfer(
    tenant: Tenant, enrollment: Enrollment, data: TransferInput
) -> Enrollment:
    """Another group from this day on. The agreed price and discounts come along.

    Each group charges for its own lessons, so half a month here and half a month
    there cost one month.
    """
    session = tenant.session
    since = data.since or clock.today()
    if since > clock.today():
        raise ApiError(ErrorCode.IN_THE_FUTURE)
    if since < enrollment.joined_on:
        raise ApiError(ErrorCode.WRONG_DATES)
    if data.group_id == enrollment.group_id:
        raise ApiError(ErrorCode.ALREADY_IN_GROUP)
    await tenant.check((Group, data.group_id))

    # Always in the same order: two opposite transfers must not wait for each other.
    ids = sorted([enrollment.group_id, data.group_id])
    groups = {group_id: await lock_group(session, group_id) for group_id in ids}
    old, new = groups[enrollment.group_id], groups[data.group_id]
    await session.refresh(enrollment, ["status"])
    _require_current(enrollment)
    if await _marked_after(tenant, enrollment, since - clock.DAY):
        raise ApiError(ErrorCode.MARKED_LATER)

    status, came_from = enrollment.status, enrollment.id
    if since == enrollment.joined_on:
        # Not a single day in the old group: it was the wrong one from the start.
        enrollment.deleted_at, came_from = clock.now(), None
    else:
        enrollment.status = EnrollmentStatus.TRANSFERRED
        enrollment.left_on = since - clock.DAY
        enrollment.left_comment = data.comment
    await save(session, enrollment, commit=False)

    place = EnrollmentInput(
        student_id=enrollment.student_id, group_id=new.id, joined_on=since
    )
    moved = await enroll(tenant, place, commit=False)
    moved.status, moved.transferred_from_id = status, came_from
    same_price = old.price_type is new.price_type
    if same_price:
        moved.price = enrollment.price
    discounts = select(Discount).where(
        Discount.enrollment_id == enrollment.id,
        or_(Discount.valid_to.is_(None), Discount.valid_to >= since),
    )
    for discount in (await session.exec(discounts)).all():
        # An amount per month means nothing in a group that is paid per lesson.
        if same_price or discount.kind is DiscountKind.PERCENT:
            session.add(
                Discount(
                    enrollment_id=moved.id,
                    kind=discount.kind,
                    value=discount.value,
                    valid_from=max(since, discount.valid_from),
                    valid_to=discount.valid_to,
                    reason=discount.reason,
                    created_by_id=tenant.id,
                )
            )
    await save(session, moved)
    return moved


async def leave(tenant: Tenant, enrollment: Enrollment, data: LeaveInput) -> None:
    left_on = data.left_on or clock.today()
    if left_on < enrollment.joined_on:
        raise ApiError(ErrorCode.WRONG_DATES)
    await lock_group(tenant.session, enrollment.group_id)  # no marks meanwhile
    await tenant.session.refresh(enrollment, ["status"])
    _require_current(enrollment)
    if await _marked_after(tenant, enrollment, left_on):
        raise ApiError(ErrorCode.MARKED_LATER)

    enrollment.left_on = left_on
    if data.completed:
        enrollment.status = EnrollmentStatus.COMPLETED
    else:
        enrollment.status = EnrollmentStatus.LEFT
        enrollment.left_reason = data.reason
    enrollment.left_comment = data.comment
    await save(tenant.session, enrollment)


async def remove(tenant: Tenant, enrollment: Enrollment) -> None:
    """Only for a mistake: a student who attended a lesson leaves instead."""
    await lock_group(tenant.session, enrollment.group_id)  # no marks meanwhile
    marked = select(LessonAttendance.id).where(
        LessonAttendance.enrollment_id == enrollment.id
    )
    if (await tenant.session.exec(marked.limit(1))).first():
        raise ApiError(ErrorCode.HAS_ATTENDED)
    enrollment.deleted_at = clock.now()
    await save(tenant.session, enrollment)


# --- discounts ------------------------------------------------------------


async def add_discount(
    tenant: Tenant, enrollment: Enrollment, data: DiscountInput
) -> None:
    discount = Discount(
        **data.model_dump(exclude={"valid_from"}),
        valid_from=data.valid_from or clock.today(),
        enrollment_id=enrollment.id,
        created_by_id=tenant.id,
    )
    if discount.valid_to is not None and discount.valid_to < discount.valid_from:
        raise ApiError(ErrorCode.WRONG_DATES)
    tenant.session.add(discount)
    await _reprice(tenant, discount)


async def end_discount(
    tenant: Tenant, discount: Discount, valid_to: date | None
) -> None:
    if valid_to is not None and valid_to < discount.valid_from:
        raise ApiError(ErrorCode.WRONG_DATES)
    discount.valid_to = valid_to
    await _reprice(tenant, discount)


async def delete_discount(tenant: Tenant, discount: Discount) -> None:
    """As if it had never been given: past charges change too."""
    discount.deleted_at = clock.now()
    await _reprice(tenant, discount)


async def _reprice(tenant: Tenant, discount: Discount) -> None:
    await reprice(
        tenant.session,
        discount.enrollment_id,
        discount.valid_from,
        created_by_id=tenant.id,
    )
    await save(tenant.session)
