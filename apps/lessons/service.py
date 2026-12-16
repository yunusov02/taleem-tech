import uuid
from datetime import date

from sqlalchemy import or_
from sqlalchemy.orm import joinedload, selectinload
from sqlmodel import select

from apps import clock
from apps.auth.models import Membership
from apps.auth.tenancy import Tenant
from apps.centre.service import get_settings
from apps.course.models import Curriculum
from apps.crud import apply, save
from apps.enrollment.models import Enrollment
from apps.errors import bad_request, conflict
from apps.group.models import Group, GroupTeacher, GroupTime
from apps.group.schedule import slots
from apps.lessons.models import Lesson, LessonAttendance
from apps.lessons.schemas import AttendanceInput, LessonInput, LessonUpdate
from apps.payments.billing import (
    discount_on,
    is_charged,
    lock_group,
    price_of,
    settle,
)
from apps.room.models import Room
from apps.student.models import Student
from apps.types import EnrollmentStatus, LessonStatus

# Everything LessonRead shows, in the same query.
WITH_DETAILS = (
    joinedload(Lesson.group),
    joinedload(Lesson.room),
    joinedload(Lesson.topic),
    joinedload(Lesson.teacher).joinedload(Membership.user),
    joinedload(Lesson.substitute_teacher).joinedload(Membership.user),
)


def _billed_on(lesson: Lesson) -> date:
    return clock.local_date(lesson.scheduled_for or lesson.starts_at)


async def _check_references(tenant: Tenant, group: Group, data: LessonInput) -> None:
    if data.room_id is not None:
        room = await tenant.get(Room, data.room_id)
        if room.branch_id != group.branch_id:
            raise bad_request("The room is in another branch")
    if data.topic_id is not None:
        topic = await tenant.get(Curriculum, data.topic_id)
        if topic.course_id != group.course_id:
            raise bad_request("The topic belongs to another course")


async def create_lesson(tenant: Tenant, data: LessonInput) -> Lesson:
    group = await tenant.get(Group, data.group_id)
    await _check_references(tenant, group, data)
    await tenant.check((Membership, data.teacher_id))
    group = await lock_group(tenant.session, group.id)
    day = clock.local_date(data.starts_at)

    lesson = Lesson(**data.model_dump(), created_by_id=tenant.id)
    if lesson.teacher_id is None:
        teacher = select(GroupTeacher.membership_id).where(
            GroupTeacher.group_id == group.id,
            GroupTeacher.valid_from <= day,
            or_(GroupTeacher.valid_to.is_(None), GroupTeacher.valid_to >= day),
        )
        lesson.teacher_id = (await tenant.session.exec(teacher)).first()

    times = await tenant.session.exec(
        select(GroupTime).where(GroupTime.group_id == group.id)
    )
    if any(slot.starts_at == lesson.starts_at for slot in slots(times, day, day)):
        lesson.scheduled_for = lesson.starts_at

    # One more lesson in the month makes each of them cheaper.
    await _settle(tenant, group, lesson)
    return lesson


async def update_lesson(tenant: Tenant, lesson: Lesson, data: LessonUpdate) -> None:
    group = await lock_group(tenant.session, lesson.group_id)
    await _check_references(tenant, group, data)
    await tenant.check((Membership, data.substitute_teacher_id))
    apply(lesson, data)
    await _settle(tenant, group, lesson)


async def cancel_lesson(tenant: Tenant, lesson: Lesson, reason: str) -> None:
    """Nobody pays for it. The rest of the month then costs the whole price."""
    group = await lock_group(tenant.session, lesson.group_id)
    await tenant.session.refresh(lesson, ["status"])
    if lesson.status is LessonStatus.CANCELLED:
        raise conflict("The lesson has already been cancelled")
    lesson.status = LessonStatus.CANCELLED
    lesson.cancel_reason = reason
    await _settle(tenant, group, lesson)


async def delete_lesson(tenant: Tenant, lesson: Lesson) -> None:
    """Only a lesson that was added by mistake. Others are cancelled."""
    group = await lock_group(tenant.session, lesson.group_id)
    marked = select(LessonAttendance.id).where(LessonAttendance.lesson_id == lesson.id)
    if (await tenant.session.exec(marked.limit(1))).first():
        raise conflict("Attendance has been marked: cancel the lesson instead")
    lesson.deleted_at = clock.now()
    await _settle(tenant, group, lesson)


async def _settle(tenant: Tenant, group: Group, lesson: Lesson) -> None:
    await save(tenant.session, lesson, commit=False)
    await settle(
        tenant.session,
        group,
        _billed_on(lesson),
        created_by_id=tenant.id,
        lesson_id=lesson.id,
    )
    await save(tenant.session)


# --- attendance -----------------------------------------------------------


async def _expected(tenant: Tenant, lesson: Lesson) -> list[Enrollment]:
    """Students who were in the group on the day of the lesson."""
    day = clock.local_date(lesson.starts_at)
    statement = (
        select(Enrollment)
        .join(Student, Student.id == Enrollment.student_id)
        .where(
            Enrollment.group_id == lesson.group_id,
            Enrollment.status != EnrollmentStatus.FROZEN,
            Enrollment.joined_on <= day,
            or_(Enrollment.left_on.is_(None), Enrollment.left_on >= day),
        )
        .options(joinedload(Enrollment.student), selectinload(Enrollment.discounts))
        .order_by(Student.last_name, Student.first_name)
    )
    return (await tenant.session.exec(statement)).all()


async def _marked(tenant: Tenant, lesson: Lesson) -> dict[uuid.UUID, LessonAttendance]:
    statement = (
        select(LessonAttendance)
        .where(LessonAttendance.lesson_id == lesson.id)
        .options(joinedload(LessonAttendance.student))
        .execution_options(populate_existing=True)
    )
    return {row.student_id: row for row in (await tenant.session.exec(statement)).all()}


async def get_roster(tenant: Tenant, lesson: Lesson) -> list[dict]:
    """Who should be at the lesson, and who has been marked."""
    marked = await _marked(tenant, lesson)
    rows = [
        {
            "student": enrollment.student,
            "status": mark.status if mark else None,
            "note": mark.note if mark else None,
        }
        for enrollment in await _expected(tenant, lesson)
        for mark in [marked.pop(enrollment.student_id, None)]
    ]
    # Marked earlier, but frozen since then.
    rows += [
        {"student": mark.student, "status": mark.status, "note": mark.note}
        for mark in marked.values()
    ]
    return rows


async def mark_attendance(
    tenant: Tenant, lesson: Lesson, data: AttendanceInput
) -> None:
    """Save the marks and charge for the lesson, all in one transaction.

    Can be repeated: a corrected mark corrects the charge. Students who are not
    listed stay as they were.
    """
    session = tenant.session
    group = await lock_group(session, lesson.group_id)
    await session.refresh(lesson, ["status"])
    if lesson.status is LessonStatus.CANCELLED:
        raise conflict("The lesson has been cancelled")
    day = clock.local_date(lesson.starts_at)
    if day > clock.today():
        raise conflict("The lesson has not taken place yet")

    rules = await get_settings(session)
    enrollments = {row.student_id: row for row in await _expected(tenant, lesson)}
    marked = await _marked(tenant, lesson)
    if (
        unknown := {m.student_id for m in data.marks}
        - enrollments.keys()
        - marked.keys()
    ):
        listed = ", ".join(sorted(map(str, unknown)))
        raise bad_request(f"Not in the group on that day: {listed}")

    for mark in data.marks:
        row = marked.get(mark.student_id)
        if row is None:
            enrollment = enrollments[mark.student_id]
            price = price_of(enrollment, group)
            row = LessonAttendance(
                lesson_id=lesson.id,
                student_id=mark.student_id,
                enrollment_id=enrollment.id,
                price=price,
                discount=discount_on(enrollment.discounts, price, day),
            )
        else:
            row.updated_at = clock.now()
        row.status = mark.status
        row.note = mark.note
        row.is_charged = is_charged(mark.status, group.price_type, rules)
        row.marked_by_id = tenant.id
        session.add(row)

    lesson.status = LessonStatus.HELD
    await _settle(tenant, group, lesson)
