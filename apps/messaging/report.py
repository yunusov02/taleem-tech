"""The evening report: the day of a centre in one message to its director."""

import uuid
from typing import Any

from sqlmodel import func, select

from apps import clock
from apps.auth.tenancy import Tenant, load_tenant
from apps.dashboard.service import read_numbers
from apps.db.session import AsyncSessionLocal
from apps.enrollment.models import Enrollment
from apps.lessons.models import Lesson, LessonAttendance
from apps.marketing.models import Lead
from apps.messaging.templates import say_day, say_money
from apps.types import AttendanceStatus, EnrollmentStatus

CAME = (AttendanceStatus.PRESENT, AttendanceStatus.LATE)


def _of_today(tenant: Tenant) -> dict[str, dict[str, Any]]:
    """What the first page of the program shows by the month."""
    today = clock.today()
    start, end = clock.at(today), clock.at(today + clock.DAY)

    def enrollments(*conditions: Any) -> Any:
        return (
            select(func.count())
            .select_from(Enrollment)
            .where(
                Enrollment.deleted_at.is_(None),
                *tenant.visible(Enrollment),
                *conditions,
            )
            .scalar_subquery()
        )

    marks = (
        select(func.count())
        .select_from(LessonAttendance)
        .join(Lesson, Lesson.id == LessonAttendance.lesson_id)
        .where(
            Lesson.starts_at >= start,
            Lesson.starts_at < end,
            Lesson.deleted_at.is_(None),
            *tenant.visible(Lesson),
        )
    )
    leads = (
        select(func.count())
        .select_from(Lead)
        .where(
            Lead.deleted_at.is_(None), Lead.created_at >= start, *tenant.visible(Lead)
        )
    )
    return {
        "students": {
            "joined": enrollments(
                Enrollment.joined_on == today, Enrollment.transferred_from_id.is_(None)
            ),
            "left": enrollments(
                Enrollment.status == EnrollmentStatus.LEFT, Enrollment.left_on == today
            ),
        },
        "lessons": {
            "expected": marks.scalar_subquery(),
            "came": marks.where(LessonAttendance.status.in_(CAME)).scalar_subquery(),
        },
        "leads": {"new": leads.scalar_subquery()},
    }


async def write_report(membership_id: uuid.UUID) -> str | None:
    """None: nothing has happened today, so there is nothing to disturb with."""
    async with AsyncSessionLocal() as session:
        tenant = await load_tenant(session, membership_id)
        if tenant is None:
            return None
        numbers = await read_numbers(tenant, **_of_today(tenant))
    return _say(tenant.centre.name, numbers)


def _say(centre: str, numbers: dict[str, dict]) -> str | None:
    students, lessons = numbers["students"], numbers["lessons"]
    money, leads = numbers["money"], numbers["leads"]
    happened = (
        lessons["today"],
        lessons["cancelled_today"],
        money["received_today"],
        leads["new"],
        students["joined"],
        students["left"],
    )
    if not any(happened):
        return None

    # Every line: the text, and whether it is worth reading today.
    lines = [
        (f"{centre}, {say_day(clock.today())}", True),
        ("", True),
        (f"O'tilgan darslar: {lessons['held_today']} ta", lessons["today"]),
        (f"Bekor qilindi: {lessons['cancelled_today']} ta", lessons["cancelled_today"]),
        (
            f"Davomat: {lessons['expected']} kishidan {lessons['came']} tasi keldi",
            lessons["expected"],
        ),
        (f"Davomati belgilanmagan: {lessons['unmarked']} ta dars", lessons["unmarked"]),
        ("", True),
        (f"Bugungi tushum: {say_money(money['received_today'])} so'm", True),
        (
            f"Qarzdorlar: {money['debtors']} kishi, {say_money(money['debt'])} so'm",
            money["debtors"],
        ),
        ("", True),
        (f"Yangi lidlar: {leads['new']} ta", True),
        (f"Bajarilmagan vazifalar: {leads['tasks_due']} ta", leads["tasks_due"]),
        (f"Guruhga qo'shildi: {students['joined']} kishi", students["joined"]),
        (f"Guruhdan ketdi: {students['left']} kishi", students["left"]),
    ]
    return "\n".join(text for text, is_shown in lines if is_shown)
