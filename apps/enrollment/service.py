from datetime import date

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
)
from apps.errors import bad_request, conflict
from apps.group.models import Group
from apps.group.schedule import RUNNING
from apps.group.service import TAKES_PLACE, count_students
from apps.lessons.models import Lesson, LessonAttendance
from apps.payments.billing import lock_group, reprice
from apps.student.models import Student
from apps.types import EnrollmentStatus, StudentStatus


async def enroll(tenant: Tenant, data: EnrollmentInput) -> Enrollment:
    if data.price is not None:
        tenant.require(Permission.PRICES_MANAGE)
    student = await tenant.get(Student, data.student_id)
    # The lock keeps two people from taking the last place at the same time.
    group = await tenant.get(Group, data.group_id, lock=True)
    joined_on = data.joined_on or clock.today()

    if group.status not in RUNNING:
        raise conflict("The group is closed")
    if group.max_students is not None:
        if await count_students(tenant, group.id) >= group.max_students:
            raise conflict("The group is full")

    earlier = select(Enrollment).where(
        Enrollment.student_id == student.id, Enrollment.group_id == group.id
    )
    for enrollment in (await tenant.session.exec(earlier)).all():
        if enrollment.status in TAKES_PLACE:
            raise conflict("The student is already in this group")
        if enrollment.left_on is not None and enrollment.left_on >= joined_on:
            raise conflict(f"The student was in this group until {enrollment.left_on}")

    if student.status in (StudentStatus.LEFT, StudentStatus.GRADUATED):
        student.status = StudentStatus.ACTIVE
    enrollment = Enrollment(
        student_id=student.id,
        group_id=group.id,
        joined_on=joined_on,
        price=data.price,
        created_by_id=tenant.id,
    )
    await save(tenant.session, enrollment)
    return enrollment


def _require_current(enrollment: Enrollment) -> None:
    if enrollment.status not in TAKES_PLACE:
        raise conflict("The student is no longer in this group")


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


async def leave(tenant: Tenant, enrollment: Enrollment, data: LeaveInput) -> None:
    _require_current(enrollment)
    left_on = data.left_on or clock.today()
    if left_on < enrollment.joined_on:
        raise bad_request("`left_on` is earlier than the day the student joined")
    await lock_group(tenant.session, enrollment.group_id)  # no marks meanwhile
    if await _marked_after(tenant, enrollment, left_on):
        raise conflict("The student was marked in a lesson after this day")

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
        raise conflict("The student has attended lessons: use `leave`")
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
        raise bad_request("`valid_to` is earlier than `valid_from`")
    tenant.session.add(discount)
    await _reprice(tenant, discount)


async def end_discount(
    tenant: Tenant, discount: Discount, valid_to: date | None
) -> None:
    if valid_to is not None and valid_to < discount.valid_from:
        raise bad_request("`valid_to` is earlier than `valid_from`: delete it instead")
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
