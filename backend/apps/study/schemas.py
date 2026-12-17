import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, Field, PlainSerializer, model_validator

from apps.schemas import Input, Output, Reference, partial
from apps.study.models import LINK
from apps.types import ExamKind, HomeworkStatus


def _http(link: str) -> str:
    if not link.startswith(("https://", "http://")) or " " in link:
        raise ValueError("A link begins with https://")
    return link


Link = Annotated[str, Field(max_length=LINK), AfterValidator(_http)]
Points = Annotated[Decimal, Field(ge=0, le=1000, max_digits=6, decimal_places=2)]
# "6.5", not "6.50": bands and points are read by people.
Score = Annotated[
    Decimal,
    PlainSerializer(
        lambda score: f"{score.normalize():f}", return_type=str, when_used="json"
    ),
]


# --- homework -------------------------------------------------------------


class HomeworkInput(Input):
    text: str = Field(min_length=1, max_length=2000)
    link: Link | None = None


class HomeworkRead(Output):
    id: uuid.UUID
    text: str
    link: str | None


class HomeworkRow(Output):
    student: Reference
    status: HomeworkStatus | None  # empty: not checked yet
    note: str | None


class HomeworkCheck(HomeworkRead):
    given_at: datetime  # the lesson it was given at
    rows: list[HomeworkRow]


class LessonStudy(Output):
    """What a teacher needs besides the list of names."""

    topics: list[Reference]
    next_topic_id: uuid.UUID | None  # after the last one that was taught
    homework: HomeworkRead | None  # given at this lesson
    check: HomeworkCheck | None  # given before, checked now


class HomeworkMarkInput(Input):
    student_id: uuid.UUID
    status: HomeworkStatus | None  # null takes the mark back
    note: str | None = Field(default=None, max_length=200)


class _OncePerStudent(Input):
    @model_validator(mode="after")
    def _once(self):
        rows = next(iter(self.__dict__.values()))
        if len({row.student_id for row in rows}) != len(rows):
            raise ValueError("A student is listed twice")
        return self


class HomeworkMarksInput(_OncePerStudent):
    marks: list[HomeworkMarkInput] = Field(min_length=1, max_length=200)


# --- exams ----------------------------------------------------------------


class ExamInput(Input):
    group_id: uuid.UUID
    name: str = Field(min_length=1, max_length=100)
    kind: ExamKind = ExamKind.POINTS
    held_on: date
    max_score: Annotated[Points, Field(gt=0)] | None = None  # only for `points`

    @model_validator(mode="after")
    def _scale(self):
        if (self.kind is ExamKind.POINTS) == (self.max_score is None):
            raise ValueError("`max_score` is needed for `points`, and only for it")
        return self


class _ExamChanges(Input):
    name: str = Field(min_length=1, max_length=100)
    held_on: date


ExamUpdate = partial("ExamUpdate", _ExamChanges)


class ExamRead(Output):
    id: uuid.UUID
    group: Reference
    name: str
    kind: ExamKind
    held_on: date
    highest: Score  # what can be reached
    results_count: int = 0
    average: Score | None = None


class ExamRow(Output):
    student: Reference
    parts: dict[str, Score] | None  # empty: no result yet
    score: Score | None
    level: str | None
    note: str | None


class ExamPart(Output):
    name: str
    highest: Score
    step: Score


class ExamDetail(ExamRead):
    parts: list[ExamPart]
    rows: list[ExamRow]  # the best first


class ResultInput(Input):
    student_id: uuid.UUID
    parts: dict[str, Points] | None  # null: did not take part
    note: str | None = Field(default=None, max_length=200)


class ResultsInput(_OncePerStudent):
    results: list[ResultInput] = Field(min_length=1, max_length=200)


# --- materials ------------------------------------------------------------


class MaterialInput(Input):
    """For every group of a course, or for one group."""

    course_id: uuid.UUID | None = None
    group_id: uuid.UUID | None = None
    topic_id: uuid.UUID | None = None
    name: str = Field(min_length=1, max_length=150)
    link: Link
    for_students: bool = True

    @model_validator(mode="after")
    def _one_owner(self):
        if (self.course_id is None) == (self.group_id is None):
            raise ValueError("Send either `course_id` or `group_id`")
        return self


MaterialUpdate = partial(
    "MaterialUpdate", MaterialInput, exclude={"course_id", "group_id"}
)


class MaterialRead(Output):
    id: uuid.UUID
    group_id: uuid.UUID | None
    topic: Reference | None
    name: str
    link: str
    for_students: bool


# --- how a student is getting on ------------------------------------------


class HomeworkCount(Output):
    done: int
    partly: int
    missed: int


class GroupProgress(Output):
    group: Reference
    course: str
    lessons: int  # that were marked
    present: int
    late: int
    absent: int
    excused: int
    grade: Score | None  # the average
    homework: HomeworkCount
    topics: list[str]


class ProgressGrade(Output):
    group: str
    day: date
    grade: int
    topic: str | None


class ProgressExam(Output):
    id: uuid.UUID
    group: str
    name: str
    kind: ExamKind
    held_on: date
    parts: dict[str, Score]
    score: Score
    highest: Score
    level: str | None
    note: str | None


class Progress(Output):
    first: date
    last: date
    groups: list[GroupProgress]
    grades: list[ProgressGrade]  # the newest first
    exams: list[ProgressExam]  # the newest first


# --- certificates ---------------------------------------------------------


class CertificateInput(Input):
    student_id: uuid.UUID
    group_id: uuid.UUID | None = None
    # Left out: the name of the course of the group.
    course_name: str | None = Field(default=None, min_length=1, max_length=150)
    result: str | None = Field(default=None, max_length=100)
    issued_on: date | None = None  # left out: today

    @model_validator(mode="after")
    def _for_what(self):
        if self.group_id is None and self.course_name is None:
            raise ValueError("Send `group_id` or `course_name`")
        return self


class GroupCertificatesInput(Input):
    student_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)
    result: str | None = Field(default=None, max_length=100)
    issued_on: date | None = None


class CertificateRead(Output):
    id: uuid.UUID
    student_id: uuid.UUID
    number: int
    student_name: str
    course_name: str
    result: str | None
    issued_on: date
    link: str  # what the QR code opens


class CertificateCheck(Output):
    """What anybody sees who reads the QR code."""

    number: int
    student_name: str
    course_name: str
    result: str | None
    issued_on: date
    centre: str
    is_valid: bool


# --- for the family -------------------------------------------------------


class FamilyHomework(Output):
    group: str
    given_at: datetime
    text: str
    link: str | None
    status: HomeworkStatus | None  # empty: not checked yet


class FamilyMaterial(Output):
    id: uuid.UUID
    group: str
    topic: str | None
    name: str
    link: str


class FamilyStudy(Progress):
    homework: list[FamilyHomework]  # the newest first
    materials: list[FamilyMaterial]
    certificates: list[CertificateRead]
