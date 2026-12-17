import uuid
from datetime import date

from pydantic import BaseModel
from sqlalchemy import ColumnElement, or_
from sqlalchemy.orm import joinedload, selectinload
from sqlalchemy.orm.interfaces import ORMOption
from sqlmodel import select

from apps import clock
from apps.auth.models import Membership
from apps.auth.tenancy import Tenant
from apps.centre.service import get_settings
from apps.coins.service import settle_lesson
from apps.course.models import Curriculum
from apps.crud import apply, save
from apps.door.service import get_arrivals, suggest
from apps.enrollment.freezing import in_group_on
from apps.enrollment.models import Enrollment
from apps.errors import ApiError, ErrorCode
from apps.group.conflicts import check_lesson, lock_schedule
from apps.group.models import Group, GroupTeacher, GroupTime
from apps.group.schedule import slots
from apps.lessons.models import Lesson, LessonAttendance
from apps.lessons.schemas import (
    AttendanceInput,
    LessonInput,
    LessonUpdate,
    MoveLessonInput,
    TopicInput,
)
from apps.marketing.tasks import follow_lesson
from apps.payments.billing import (
    discount_on,
    is_charged,
    lock_group,
    period_of,
    price_of,
    settle,
)
from apps.room.models import Room
from apps.student.models import Student
from apps.types import LessonStatus

# Everything LessonRead shows, in the same query.
WITH_DETAILS = (
    joinedload(Lesson.group),
    joinedload(Lesson.room),
    joinedload(Lesson.topic),
    joinedload(Lesson.teacher).joinedload(Membership.user),
    joinedload(Lesson.substitute_teacher).joinedload(Membership.user),
)


def is_unmarked() -> list[ColumnElement[bool]]:
    """It is over, but nobody has said who came: nobody has been charged for it."""
    return [Lesson.status == LessonStatus.PLANNED, Lesson.ends_at < clock.now()]


def _billed_on(lesson: Lesson) -> date:
    return clock.local_date(lesson.scheduled_for or lesson.starts_at)


async def _check_references(tenant: Tenant, group: Group, data: BaseModel) -> None:
    if getattr(data, "room_id", None) is not None:
        room = await tenant.get(Room, data.room_id)
        if room.branch_id != group.branch_id:
            raise ApiError(ErrorCode.ROOM_IN_ANOTHER_BRANCH)
    if getattr(data, "topic_id", None) is not None:
        topic = await tenant.get(Curriculum, data.topic_id)
        if topic.course_id != group.course_id:
            raise ApiError(ErrorCode.TOPIC_OF_ANOTHER_COURSE)


async def create_lesson(tenant: Tenant, data: LessonInput) -> Lesson:
    group = await tenant.get(Group, data.group_id)
    await _check_references(tenant, group, data)
    await tenant.check((Membership, data.teacher_id))
    await lock_schedule(tenant.session)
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

    await check_lesson(tenant.session, lesson)
    # One more lesson in the month makes each of them cheaper.
    await _settle(tenant, group, lesson)
    return lesson


async def update_lesson(tenant: Tenant, lesson: Lesson, data: LessonUpdate) -> None:
    await lock_schedule(tenant.session)
    group = await lock_group(tenant.session, lesson.group_id)
    await _check_references(tenant, group, data)
    await tenant.check((Membership, data.substitute_teacher_id))
    apply(lesson, data)
    if data.room_id is not None or data.substitute_teacher_id is not None:
        await check_lesson(tenant.session, lesson)
    await _settle(tenant, group, lesson)


async def set_topic(tenant: Tenant, lesson: Lesson, data: TopicInput) -> None:
    """Whoever gives the lesson says what it was about. Nothing else is changed."""
    await _check_references(
        tenant, await tenant.session.get_one(Group, lesson.group_id), data
    )
    lesson.topic_id = data.topic_id
    await save(tenant.session, lesson)


async def move_lesson(tenant: Tenant, lesson: Lesson, data: MoveLessonInput) -> None:
    """To another day or time. It is still paid for in the month it was planned for."""
    await lock_schedule(tenant.session)
    group = await lock_group(tenant.session, lesson.group_id)
    await tenant.session.refresh(lesson, ["status"])
    if lesson.status is not LessonStatus.PLANNED:
        held = lesson.status is LessonStatus.HELD
        code = ErrorCode.LESSON_MARKED if held else ErrorCode.LESSON_CANCELLED
        raise ApiError(code)

    before = _billed_on(lesson)
    length = lesson.ends_at - lesson.starts_at
    lesson.starts_at = data.starts_at
    lesson.ends_at = data.ends_at or data.starts_at + length
    if clock.local_date(lesson.ends_at) != clock.local_date(lesson.starts_at):
        raise ApiError(ErrorCode.WRONG_DATES)
    if "room_id" in data.model_fields_set:
        await _check_references(tenant, group, data)
        lesson.room_id = data.room_id
    await check_lesson(tenant.session, lesson)
    await follow_lesson(tenant.session, lesson)
    await _settle(tenant, group, lesson, before)


async def restore_lesson(tenant: Tenant, lesson: Lesson) -> None:
    """It was cancelled by mistake. Marks that had been made count again."""
    await lock_schedule(tenant.session)
    group = await lock_group(tenant.session, lesson.group_id)
    await tenant.session.refresh(lesson, ["status"])
    if lesson.status is not LessonStatus.CANCELLED:
        raise ApiError(ErrorCode.LESSON_NOT_CANCELLED)
    await check_lesson(tenant.session, lesson)
    marked = await _marked(tenant, lesson)
    lesson.status = LessonStatus.HELD if marked else LessonStatus.PLANNED
    lesson.cancel_reason = lesson.holiday_id = None
    await _settle(tenant, group, lesson)


async def cancel_lesson(tenant: Tenant, lesson: Lesson, reason: str) -> None:
    """Nobody pays for it. The rest of the month then costs the whole price."""
    group = await lock_group(tenant.session, lesson.group_id)
    await tenant.session.refresh(lesson, ["status"])
    if lesson.status is LessonStatus.CANCELLED:
        raise ApiError(ErrorCode.LESSON_CANCELLED)
    lesson.status = LessonStatus.CANCELLED
    lesson.cancel_reason = reason
    await _settle(tenant, group, lesson)


async def delete_lesson(tenant: Tenant, lesson: Lesson) -> None:
    """Only an extra lesson that was added by mistake. Others are cancelled."""
    if lesson.scheduled_for is not None:
        raise ApiError(ErrorCode.LESSON_IN_SCHEDULE)  # it would be created again
    group = await lock_group(tenant.session, lesson.group_id)
    marked = select(LessonAttendance.id).where(LessonAttendance.lesson_id == lesson.id)
    if (await tenant.session.exec(marked.limit(1))).first():
        raise ApiError(ErrorCode.LESSON_MARKED)
    lesson.deleted_at = clock.now()
    await _settle(tenant, group, lesson)


async def _settle(
    tenant: Tenant, group: Group, lesson: Lesson, before: date | None = None
) -> None:
    """`before`: the day the lesson was billed on, if an extra lesson was moved."""
    await save(tenant.session, lesson, commit=False)
    days = {period_of(group, day): day for day in (before, _billed_on(lesson)) if day}
    for day in days.values():
        await settle(
            tenant.session,
            group,
            day,
            created_by_id=tenant.id,
            lesson_id=lesson.id,
        )
    rules = await get_settings(tenant.session)
    if rules.coins_per_lesson is not None:
        await settle_lesson(tenant.session, lesson, rules.coins_per_lesson)
    await save(tenant.session)


# --- attendance -----------------------------------------------------------


async def get_expected(
    tenant: Tenant, lesson: Lesson, *options: ORMOption
) -> list[Enrollment]:
    """Students who were in the group on the day of the lesson."""
    day = clock.local_date(lesson.starts_at)
    statement = (
        select(Enrollment)
        .join(Student, Student.id == Enrollment.student_id)
        .where(Enrollment.group_id == lesson.group_id, in_group_on(day))
        .options(joinedload(Enrollment.student), *options)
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
    arrivals = await get_arrivals(tenant.session, lesson)
    rows = [
        {
            "student": enrollment.student,
            "arrived_at": arrived_at,
            "suggested": suggest(lesson, arrived_at),
            "status": mark.status if mark else None,
            "note": mark.note if mark else None,
            "grade": mark.grade if mark else None,
        }
        for enrollment in await get_expected(tenant, lesson)
        for mark in [marked.pop(enrollment.student_id, None)]
        for arrived_at in [arrivals.get(enrollment.student_id)]
    ]
    # Marked earlier, but frozen since then.
    rows += [
        {
            "student": mark.student,
            "status": mark.status,
            "note": mark.note,
            "grade": mark.grade,
        }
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
        raise ApiError(ErrorCode.LESSON_CANCELLED)
    day = clock.local_date(lesson.starts_at)
    if day > clock.today():
        raise ApiError(ErrorCode.LESSON_NOT_YET)

    rules = await get_settings(session)
    expected = await get_expected(tenant, lesson, selectinload(Enrollment.discounts))
    enrollments = {row.student_id: row for row in expected}
    marked = await _marked(tenant, lesson)
    if (
        unknown := {m.student_id for m in data.marks}
        - enrollments.keys()
        - marked.keys()
    ):
        listed = ", ".join(sorted(map(str, unknown)))
        raise ApiError(ErrorCode.NOT_ON_THE_ROSTER, students=listed)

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
        row.grade = mark.grade
        row.is_charged = is_charged(mark.status, group.price_type, rules)
        row.marked_by_id = tenant.id
        session.add(row)

    lesson.status = LessonStatus.HELD
    await _settle(tenant, group, lesson)
