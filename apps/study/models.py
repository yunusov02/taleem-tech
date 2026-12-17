import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import CheckConstraint, Index, Numeric, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from apps import clock
from apps.auth.models import Membership
from apps.course.models import Course, Curriculum
from apps.db.basemodel import (
    TIMESTAMP,
    CentreOwned,
    SoftDelete,
    Table,
    choice,
    reference,
    related,
)
from apps.group.models import Group
from apps.lessons.models import Lesson
from apps.student.models import Student
from apps.types import ExamKind, HomeworkStatus

LINK = 500
SCORE = Numeric(6, 2)


class Homework(Table, CentreOwned, SoftDelete, table=True):
    """Given at a lesson, checked at the next one."""

    __table_args__ = (
        Index(
            "uq_homework_lesson",
            "lesson_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    lesson_id: uuid.UUID = reference("lesson.id", index=False)
    text: str = Field(nullable=False)
    link: str | None = Field(default=None, max_length=LINK)
    created_by_id: uuid.UUID | None = reference("membership.id", optional=True)

    lesson: Lesson = related()


class HomeworkMark(Table, CentreOwned, table=True):
    __tablename__ = "homework_mark"
    __table_args__ = (
        Index("uq_homework_mark_student", "homework_id", "student_id", unique=True),
    )

    homework_id: uuid.UUID = reference("homework.id", index=False)
    student_id: uuid.UUID = reference("student.id")
    status: HomeworkStatus = Field(sa_type=choice(HomeworkStatus), nullable=False)
    note: str | None = Field(default=None, max_length=200)
    updated_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)
    marked_by_id: uuid.UUID | None = reference("membership.id", optional=True)


class Exam(Table, CentreOwned, SoftDelete, table=True):
    """A test of one group: an own one, or a rehearsal of IELTS, CEFR or DTM."""

    __table_args__ = (
        Index("ix_exam_group", "group_id", "held_on"),
        # The others have a scale of their own: scores.py.
        CheckConstraint("(kind = 'points') = (max_score IS NOT NULL)", name="scale"),
        CheckConstraint("max_score > 0", name="max_score"),
    )

    group_id: uuid.UUID = reference("groups.id", index=False)
    name: str = Field(max_length=100, nullable=False)
    kind: ExamKind = Field(sa_type=choice(ExamKind), nullable=False)
    held_on: date = Field(default_factory=clock.today, nullable=False)
    max_score: Decimal | None = Field(default=None, sa_type=SCORE)
    created_by_id: uuid.UUID | None = reference("membership.id", optional=True)

    group: Group = related()


class ExamResult(Table, CentreOwned, table=True):
    __tablename__ = "exam_result"
    __table_args__ = (
        Index("uq_exam_result_student", "exam_id", "student_id", unique=True),
        CheckConstraint("score >= 0", name="score"),
    )

    exam_id: uuid.UUID = reference("exam.id", index=False)
    student_id: uuid.UUID = reference("student.id")
    parts: dict[str, Any] = Field(sa_type=JSONB, nullable=False)  # as typed in
    score: Decimal = Field(sa_type=SCORE, nullable=False)  # counted from the parts
    level: str | None = Field(default=None, max_length=10)
    note: str | None = Field(default=None, max_length=200)
    updated_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)
    marked_by_id: uuid.UUID | None = reference("membership.id", optional=True)

    exam: Exam = related()


class Material(Table, CentreOwned, SoftDelete, table=True):
    """A link to a book, a record or a video. The files stay where they are."""

    __table_args__ = (CheckConstraint("link LIKE 'http%'", name="link"),)

    course_id: uuid.UUID = reference("course.id")
    group_id: uuid.UUID | None = reference("groups.id", optional=True)  # only for it
    topic_id: uuid.UUID | None = reference("curriculum.id", optional=True)
    name: str = Field(max_length=150, nullable=False)
    link: str = Field(max_length=LINK, nullable=False)
    for_students: bool = Field(default=True, nullable=False)  # or only for teachers
    created_by_id: uuid.UUID | None = reference("membership.id", optional=True)

    topic: Curriculum | None = related()
    course: Course = related()


class Certificate(Table, CentreOwned, SoftDelete, table=True):
    """What is printed on it is kept as it was on that day. Deleted: not valid."""

    __table_args__ = (
        Index("uq_certificate_number", "centre_id", "number", unique=True),
    )

    number: int = Field(nullable=False)
    student_id: uuid.UUID = reference("student.id")
    group_id: uuid.UUID | None = reference("groups.id", optional=True)
    student_name: str = Field(max_length=150, nullable=False)
    course_name: str = Field(max_length=150, nullable=False)
    result: str | None = Field(default=None, max_length=100)  # "B2", "IELTS 6.5"
    issued_on: date = Field(default_factory=clock.today, nullable=False)
    created_by_id: uuid.UUID | None = reference("membership.id", optional=True)

    student: Student = related()
    created_by: Membership | None = related()
