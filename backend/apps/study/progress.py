"""How a student is getting on: lessons, grades, homework and exams of some months."""

import uuid
from collections.abc import Sequence
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import joinedload
from sqlmodel import func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.course.models import Course, Curriculum
from apps.enrollment.freezing import in_group_on
from apps.enrollment.models import Enrollment
from apps.family.access import Family
from apps.group.models import Group
from apps.group.service import TAKES_PLACE
from apps.lessons.models import Lesson, LessonAttendance
from apps.study import scores
from apps.study.certificates import describe, get_certificates
from apps.study.models import Exam, ExamResult, Homework, HomeworkMark, Material
from apps.study.service import materials_of
from apps.types import AttendanceStatus, HomeworkStatus

USUAL = timedelta(days=90)
GRADES = 60
HOMEWORK = 10


async def get_progress(
    session: AsyncSession,
    student_id: uuid.UUID,
    first: date | None = None,
    last: date | None = None,
    *,
    lessons: Sequence[Any] = (),
    exams: Sequence[Any] = (),
) -> dict[str, Any]:
    """The last two: conditions for a person who may not see all groups."""
    last = last or clock.today()
    first = first or last - USUAL
    in_time = (
        Lesson.starts_at >= clock.at(first),
        Lesson.starts_at < clock.at(last + clock.DAY),
        Lesson.deleted_at.is_(None),
        *lessons,
    )
    marked = (
        select(LessonAttendance, Lesson, Group, Course.name, Curriculum.name)
        .join(Lesson, Lesson.id == LessonAttendance.lesson_id)
        .join(Group, Group.id == Lesson.group_id)
        .join(Course, Course.id == Group.course_id)
        .outerjoin(Curriculum, Curriculum.id == Lesson.topic_id)
        .where(LessonAttendance.student_id == student_id, *in_time)
        .order_by(Lesson.starts_at, Lesson.id)
        .execution_options(include_deleted=True)
    )
    groups: dict[uuid.UUID, dict[str, Any]] = {}
    grades = []
    for mark, lesson, group, course, topic in (await session.exec(marked)).all():
        row = groups.setdefault(
            group.id,
            {
                "group": group,
                "course": course,
                "lessons": 0,
                **{status.value: 0 for status in AttendanceStatus},
                "grades": [],
                "homework": {status.value: 0 for status in HomeworkStatus},
                "topics": [],
            },
        )
        row["lessons"] += 1
        row[mark.status.value] += 1
        if topic and topic not in row["topics"]:
            row["topics"].append(topic)
        if mark.grade is not None:
            row["grades"].append(mark.grade)
            grades.append(
                {
                    "group": group.name,
                    "day": clock.local_date(lesson.starts_at),
                    "grade": mark.grade,
                    "topic": topic,
                }
            )
    checked = (
        select(Lesson.group_id, HomeworkMark.status, func.count())
        .join(Homework, Homework.id == HomeworkMark.homework_id)
        .join(Lesson, Lesson.id == Homework.lesson_id)
        .where(
            HomeworkMark.student_id == student_id,
            Homework.deleted_at.is_(None),
            *in_time,
        )
        .group_by(Lesson.group_id, HomeworkMark.status)
    )
    for group_id, status, count in (await session.exec(checked)).all():
        if row := groups.get(group_id):
            row["homework"][status.value] = count
    for row in groups.values():
        marks = row.pop("grades")
        row["grade"] = round(Decimal(sum(marks)) / len(marks), 1) if marks else None
    return {
        "first": first,
        "last": last,
        "groups": sorted(groups.values(), key=lambda row: row["group"].name),
        "grades": grades[::-1][:GRADES],
        "exams": await _exams(session, student_id, first, last, *exams),
    }


async def _exams(
    session: AsyncSession, student_id: uuid.UUID, first: date, last: date, *only: Any
) -> list[dict[str, Any]]:
    statement = (
        select(ExamResult)
        .join(Exam, Exam.id == ExamResult.exam_id)
        .where(
            ExamResult.student_id == student_id,
            Exam.held_on.between(first, last),
            Exam.deleted_at.is_(None),
            *only,
        )
        .options(joinedload(ExamResult.exam).joinedload(Exam.group))
        .order_by(Exam.held_on.desc(), Exam.id)
    )
    return [
        {
            "id": exam.id,
            "group": exam.group.name,
            "name": exam.name,
            "kind": exam.kind,
            "held_on": exam.held_on,
            "parts": scores.in_order(exam.kind, row.parts),
            "score": row.score,
            "highest": scores.highest(exam.kind, exam.max_score),
            "level": row.level,
            "note": row.note,
        }
        for row in (await session.exec(statement)).all()
        for exam in [row.exam]
    ]


# --- for the family -------------------------------------------------------


async def get_family_study(family: Family, student_id: uuid.UUID) -> dict[str, Any]:
    student = await family.enter(student_id)
    session = family.session
    return {
        **await get_progress(session, student.id),
        "homework": await _homework(session, student.id),
        "materials": await _materials(session, student.id),
        "certificates": [
            describe(row) for row in await get_certificates(session, student.id)
        ],
    }


def _studies(student_id: uuid.UUID) -> Any:
    return select(Enrollment.group_id).where(
        Enrollment.student_id == student_id,
        Enrollment.status.in_(TAKES_PLACE),
        Enrollment.deleted_at.is_(None),
    )


async def _homework(
    session: AsyncSession, student_id: uuid.UUID
) -> list[dict[str, Any]]:
    """Of the groups the student is in now, and only of the days they were there."""
    day = func.date(func.timezone(clock.TIMEZONE.key, Lesson.starts_at))
    statement = (
        select(Homework, Lesson.starts_at, Group.name, HomeworkMark.status)
        .join(Lesson, Lesson.id == Homework.lesson_id)
        .join(Group, Group.id == Lesson.group_id)
        .join(Enrollment, Enrollment.group_id == Group.id)
        .outerjoin(
            HomeworkMark,
            (HomeworkMark.homework_id == Homework.id)
            & (HomeworkMark.student_id == student_id),
        )
        .where(
            Enrollment.student_id == student_id,
            Enrollment.status.in_(TAKES_PLACE),
            Lesson.deleted_at.is_(None),
            in_group_on(day),
        )
        .order_by(Lesson.starts_at.desc(), Homework.id)
        .limit(HOMEWORK)
    )
    return [
        {
            "group": group,
            "given_at": given_at,
            "text": homework.text,
            "link": homework.link,
            "status": status,
        }
        for homework, given_at, group, status in (await session.exec(statement)).all()
    ]


async def _materials(
    session: AsyncSession, student_id: uuid.UUID
) -> list[dict[str, Any]]:
    statement = (
        select(Material, Group.name, Curriculum.name)
        .join(Group, Group.course_id == Material.course_id)
        .outerjoin(Curriculum, Curriculum.id == Material.topic_id)
        .where(
            Group.id.in_(_studies(student_id)),
            Material.for_students,
            *materials_of(Group.course_id, Group.id),
        )
        .order_by(Group.name, Curriculum.position.nulls_first(), Material.name)
    )
    return [
        {
            "id": material.id,
            "group": group,
            "topic": topic,
            "name": material.name,
            "link": material.link,
        }
        for material, group, topic in (await session.exec(statement)).all()
    ]
