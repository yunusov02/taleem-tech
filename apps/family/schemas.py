import uuid
from datetime import date, datetime

from apps.instalments.schemas import FamilyPlan
from apps.schemas import Money, Output
from apps.types import AttendanceStatus, LedgerKind, LessonStatus


class FamilyCentre(Output):
    name: str
    phone: str | None


class FamilyStudent(Output):
    id: uuid.UUID
    name: str
    centre: FamilyCentre


class FamilyLesson(Output):
    id: uuid.UUID
    group: str
    starts_at: datetime
    ends_at: datetime
    status: LessonStatus
    room: str | None
    teacher: str | None


class FamilyMark(Output):
    lesson_id: uuid.UUID
    group: str
    starts_at: datetime
    status: AttendanceStatus
    grade: int | None


class FamilyEntry(Output):
    """One line of the account. Lessons of one month are one line."""

    kind: LedgerKind
    amount: Money
    day: date  # the last one, if there are several
    period: date | None


class FamilyInvitation(Output):
    link: str
    bonus: Money  # for the student
    welcome: Money  # for the friend


class FamilyPage(Output):
    code: str  # to type in the application of a payment system
    can_pay: bool  # online
    invitation: FamilyInvitation | None  # if the centre thanks for bringing friends
    balance: Money  # below zero: has to be paid
    instalments: FamilyPlan | None  # the debt is paid in parts
    coins: int | None  # empty: the centre does not use them
    asks_home: bool  # where they live can be sent, or has been
    lessons: list[FamilyLesson]  # the next two weeks
    marks: list[FamilyMark]  # the newest first
    entries: list[FamilyEntry]  # the newest first
