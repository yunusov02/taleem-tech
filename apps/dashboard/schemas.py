from datetime import date

from apps.lessons.schemas import LessonRead
from apps.schemas import Money, Output, Reference


class StudentNumbers(Output):
    studying: int  # in at least one group
    without_group: int  # active, but in no group
    joined_this_month: int  # places in groups, without transfers
    left_this_month: int


class LessonNumbers(Output):
    groups: int  # active ones
    today: int  # without cancelled lessons
    held_today: int
    cancelled_today: int
    # Nobody has said who came, so nobody has been charged.
    unmarked: int
    oldest_unmarked: list[LessonRead]  # all of them: /lessons?unmarked=true


class MoneyNumbers(Output):
    received_today: Money  # after refunds
    received_this_month: Money
    debt: Money
    debtors: int


class LeadNumbers(Output):
    new_this_month: int
    open: int
    tasks_due: int  # for today and overdue
    my_tasks_due: int


class CallNumbers(Output):
    to_call_back: int  # missed, and nobody has talked to them since


class Dashboard(Output):
    """A part is empty for those who may not see it."""

    today: date
    students: StudentNumbers | None = None
    lessons: LessonNumbers | None = None
    money: MoneyNumbers | None = None
    leads: LeadNumbers | None = None
    calls: CallNumbers | None = None


class Share(Output):
    came: int
    marked: int


class BranchOverview(Output):
    branch: Reference
    received: Money  # this month
    received_before: Money  # the last month, up to the same day
    attendance: Share  # this month
    students: int  # in at least one group
    debt: Money


class OverviewLessons(Output):
    today: int
    held_today: int
    unmarked: int


class OverviewLeads(Output):
    new_this_month: int
    tasks_due: int
    forgotten: int  # open, and nobody has planned to call


class MissingStudent(Output):
    """Has missed the last three lessons."""

    student: Reference
    group: Reference


class WeakGroup(Output):
    group: Reference
    students: int
    places: int


class Overview(Output):
    today: date
    received: list[Money]  # added up, day after day; the last one is today
    received_before: list[Money]  # the whole month before
    attendance: Share
    attendance_before: Share  # up to the same day
    branches: list[BranchOverview]
    students: StudentNumbers | None = None
    lessons: OverviewLessons | None = None
    money: MoneyNumbers | None = None
    leads: OverviewLeads | None = None
    calls: CallNumbers | None = None
    missing: list[MissingStudent]
    weak_groups: list[WeakGroup]
