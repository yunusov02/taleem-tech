"""Homework, exams and materials."""

import uuid
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from sqlalchemy import ColumnElement, or_
from sqlalchemy.orm import joinedload
from sqlmodel import func, select

from apps import clock
from apps.auth.permissions import Permission
from apps.auth.tenancy import Tenant
from apps.course.models import Course, Curriculum
from apps.crud import save
from apps.enrollment.freezing import in_group_on
from apps.enrollment.models import Enrollment
from apps.errors import ApiError, ErrorCode
from apps.group.models import Group
from apps.lessons.models import Lesson
from apps.lessons.service import get_expected
from apps.student.models import Student
from apps.study import scores
from apps.study.models import Exam, ExamResult, Homework, HomeworkMark, Material
from apps.study.schemas import (
    ExamInput,
    HomeworkInput,
    HomeworkMarksInput,
    MaterialInput,
    ResultsInput,
)
from apps.types import LessonStatus

# --- homework -------------------------------------------------------------


async def get_lesson_study(tenant: Tenant, lesson: Lesson) -> dict[str, Any]:
    session = tenant.session
    topics = (
        await session.exec(
            select(Curriculum)
            .join(Group, Group.course_id == Curriculum.course_id)
            .where(Group.id == lesson.group_id)
            .order_by(Curriculum.position)
        )
    ).all()
    return {
        "topics": topics,
        "next_topic_id": await _next_topic(tenant, lesson, topics),
        "homework": await _homework_of(tenant, lesson),
        "check": await _check(tenant, lesson),
    }


async def _next_topic(
    tenant: Tenant, lesson: Lesson, topics: Sequence[Curriculum]
) -> uuid.UUID | None:
    if not topics:
        return None
    before = (
        select(Curriculum.position)
        .join(Lesson, Lesson.topic_id == Curriculum.id)
        .where(
            Lesson.group_id == lesson.group_id,
            Lesson.starts_at < lesson.starts_at,
            Lesson.status != LessonStatus.CANCELLED,
        )
        .order_by(Lesson.starts_at.desc())
        .limit(1)
        # A topic that has been removed from the plan still says how far they are.
        .execution_options(include_deleted=True)
    )
    reached = (await tenant.session.exec(before)).first() or 0
    return next((topic.id for topic in topics if topic.position > reached), None)


async def _homework_of(tenant: Tenant, lesson: Lesson) -> Homework | None:
    statement = select(Homework).where(Homework.lesson_id == lesson.id)
    return (await tenant.session.exec(statement)).first()


async def set_homework(tenant: Tenant, lesson: Lesson, data: HomeworkInput) -> None:
    if lesson.status is LessonStatus.CANCELLED:
        raise ApiError(ErrorCode.LESSON_CANCELLED)
    row = await _homework_of(tenant, lesson)
    if row is None:
        row = Homework(lesson_id=lesson.id, text="", created_by_id=tenant.id)
    row.text, row.link = data.text, data.link
    await save(tenant.session, row)


async def remove_homework(tenant: Tenant, lesson: Lesson) -> None:
    if row := await _homework_of(tenant, lesson):
        row.deleted_at = clock.now()
        await save(tenant.session, row)


async def _to_check(tenant: Tenant, lesson: Lesson) -> Homework | None:
    """What was given last, before this lesson.

    Found through this lesson, so that a substitute teacher can check it too.
    """
    statement = (
        select(Homework)
        .join(Lesson, Lesson.id == Homework.lesson_id)
        .where(
            Lesson.group_id == lesson.group_id,
            Lesson.starts_at < lesson.starts_at,
            Lesson.status != LessonStatus.CANCELLED,
            Lesson.deleted_at.is_(None),
        )
        .options(joinedload(Homework.lesson))
        .order_by(Lesson.starts_at.desc())
        .limit(1)
    )
    return (await tenant.session.exec(statement)).first()


async def _marks(tenant: Tenant, homework: Homework) -> dict[uuid.UUID, HomeworkMark]:
    statement = select(HomeworkMark).where(HomeworkMark.homework_id == homework.id)
    return {row.student_id: row for row in (await tenant.session.exec(statement)).all()}


async def _check(tenant: Tenant, lesson: Lesson) -> dict[str, Any] | None:
    homework = await _to_check(tenant, lesson)
    if homework is None:
        return None
    marks = await _marks(tenant, homework)
    return {
        "id": homework.id,
        "text": homework.text,
        "link": homework.link,
        "given_at": homework.lesson.starts_at,
        "rows": [
            {
                "student": place.student,
                "status": mark.status if mark else None,
                "note": mark.note if mark else None,
            }
            for place in await get_expected(tenant, lesson)
            for mark in [marks.get(place.student_id)]
        ],
    }


async def check_homework(
    tenant: Tenant, lesson: Lesson, data: HomeworkMarksInput
) -> None:
    homework = await _to_check(tenant, lesson)
    if homework is None:
        raise ApiError(ErrorCode.NO_HOMEWORK)
    expected = {place.student_id for place in await get_expected(tenant, lesson)}
    _all_known({mark.student_id for mark in data.marks}, expected)
    marks = await _marks(tenant, homework)
    for item in data.marks:
        row = marks.get(item.student_id)
        if item.status is None:
            if row is not None:
                await tenant.session.delete(row)
            continue
        if row is None:
            row = HomeworkMark(homework_id=homework.id, student_id=item.student_id)
        else:
            row.updated_at = clock.now()
        row.status, row.note, row.marked_by_id = item.status, item.note, tenant.id
        tenant.session.add(row)
    await save(tenant.session)


def _all_known(sent: set[uuid.UUID], known: set[uuid.UUID]) -> None:
    if unknown := sent - known:
        listed = ", ".join(sorted(map(str, unknown)))
        raise ApiError(ErrorCode.NOT_ON_THE_ROSTER, students=listed)


# --- exams ----------------------------------------------------------------


async def create_exam(tenant: Tenant, data: ExamInput) -> Exam:
    await tenant.check((Group, data.group_id))
    exam = Exam(**data.model_dump(), created_by_id=tenant.id)
    await save(tenant.session, exam)
    return exam


def exam_numbers() -> tuple[Any, Any]:
    """How many have a result and their average, as columns of a list of exams."""
    of_exam = ExamResult.exam_id == Exam.id
    return (
        select(func.count()).where(of_exam).correlate(Exam).scalar_subquery(),
        select(func.avg(ExamResult.score))
        .where(of_exam)
        .correlate(Exam)
        .scalar_subquery(),
    )


def describe_exam(exam: Exam, count: int, average: Decimal | None) -> dict[str, Any]:
    return {
        "id": exam.id,
        "group": exam.group,
        "name": exam.name,
        "kind": exam.kind,
        "held_on": exam.held_on,
        "highest": scores.highest(exam.kind, exam.max_score),
        "results_count": count,
        "average": None if average is None else round(average, 1),
    }


async def get_exam(tenant: Tenant, exam_id: uuid.UUID) -> dict[str, Any]:
    exam = await tenant.get(Exam, exam_id, joinedload(Exam.group), fresh=True)
    results = {row.student_id: row for row in await _results(tenant, exam)}
    statement = (
        select(Student)
        .where(
            or_(Student.id.in_(_takers(exam)), Student.id.in_(list(results))),
        )
        .order_by(Student.last_name, Student.first_name)
        .execution_options(include_deleted=True)
    )
    students = (await tenant.session.exec(statement)).all()
    rows = [
        {
            "student": student,
            "parts": result.parts if result else None,
            "score": result.score if result else None,
            "level": result.level if result else None,
            "note": result.note if result else None,
        }
        for student in students
        for result in [results.get(student.id)]
    ]
    rows.sort(
        key=lambda row: -1 if row["score"] is None else row["score"], reverse=True
    )
    marks = [result.score for result in results.values()]
    average = sum(marks) / len(marks) if marks else None
    return {
        **describe_exam(exam, len(marks), average),
        "parts": scores.parts_of(exam.kind, exam.max_score),
        "rows": rows,
    }


async def _results(tenant: Tenant, exam: Exam) -> Sequence[ExamResult]:
    statement = select(ExamResult).where(ExamResult.exam_id == exam.id)
    return (await tenant.session.exec(statement)).all()


def _takers(exam: Exam) -> Any:
    return select(Enrollment.student_id).where(
        Enrollment.group_id == exam.group_id, in_group_on(exam.held_on)
    )


async def set_results(tenant: Tenant, exam: Exam, data: ResultsInput) -> None:
    """Those who are not listed stay as they were."""
    known = set((await tenant.session.exec(_takers(exam))).all())
    results = {row.student_id: row for row in await _results(tenant, exam)}
    _all_known({item.student_id for item in data.results}, known | results.keys())
    for item in data.results:
        row = results.get(item.student_id)
        if item.parts is None:
            if row is not None:
                await tenant.session.delete(row)
            continue
        if not scores.fits(exam.kind, exam.max_score, item.parts):
            raise ApiError(ErrorCode.WRONG_SCORE)
        if row is None:
            row = ExamResult(exam_id=exam.id, student_id=item.student_id)
        else:
            row.updated_at = clock.now()
        row.parts = {name: f"{value:f}" for name, value in item.parts.items()}
        row.score, row.level = scores.count(exam.kind, exam.max_score, item.parts)
        row.note, row.marked_by_id = item.note, tenant.id
        tenant.session.add(row)
    await save(tenant.session)


# --- materials ------------------------------------------------------------


def _may_change(tenant: Tenant, group_id: uuid.UUID | None) -> None:
    """A teacher adds to a group of their own, the course belongs to the office."""
    if tenant.can(Permission.COURSES_MANAGE):
        return
    if group_id is None or not (
        tenant.can(Permission.ATTENDANCE_MARK) or tenant.can(Permission.GROUPS_MANAGE)
    ):
        raise ApiError(ErrorCode.FORBIDDEN)


async def _check_topic(
    tenant: Tenant, topic_id: uuid.UUID | None, course_id: uuid.UUID
) -> None:
    if topic_id is not None:
        topic = await tenant.get(Curriculum, topic_id)
        if topic.course_id != course_id:
            raise ApiError(ErrorCode.TOPIC_OF_ANOTHER_COURSE)


async def create_material(tenant: Tenant, data: MaterialInput) -> Material:
    _may_change(tenant, data.group_id)
    if data.group_id is not None:
        course_id = (await tenant.get(Group, data.group_id)).course_id
    else:
        course_id = (await tenant.get(Course, data.course_id)).id
    await _check_topic(tenant, data.topic_id, course_id)
    values = data.model_dump(exclude={"course_id"})
    material = Material(**values, course_id=course_id, created_by_id=tenant.id)
    await save(tenant.session, material)
    return material


async def check_change(
    tenant: Tenant, material: Material, topic_id: uuid.UUID | None = None
) -> None:
    _may_change(tenant, material.group_id)
    await _check_topic(tenant, topic_id, material.course_id)


def materials_of(course_id: Any, group_id: Any) -> list[ColumnElement[bool]]:
    """Those of the course, and those that only this group has."""
    return [
        Material.course_id == course_id,
        or_(Material.group_id.is_(None), Material.group_id == group_id),
    ]


async def get_materials(
    tenant: Tenant, course_id: uuid.UUID | None, group_id: uuid.UUID | None
) -> Sequence[Material]:
    statement = tenant.select(Material)
    if group_id is not None:
        group = await tenant.get(Group, group_id)
        statement = statement.where(*materials_of(group.course_id, group.id))
    else:
        course = await tenant.get(Course, course_id)
        statement = statement.where(
            Material.course_id == course.id, Material.group_id.is_(None)
        )
    statement = (
        statement.outerjoin(Curriculum, Curriculum.id == Material.topic_id)
        .options(joinedload(Material.topic))
        .order_by(Curriculum.position.nulls_first(), Material.name, Material.id)
    )
    return (await tenant.session.exec(statement)).all()
