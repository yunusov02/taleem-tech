from datetime import date

from apps.lessons.schemas import LessonRead
from apps.schemas import Money, Output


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


class Dashboard(Output):
    """A part is empty for those who may not see it."""

    today: date
    students: StudentNumbers | None = None
    lessons: LessonNumbers | None = None
    money: MoneyNumbers | None = None
    leads: LeadNumbers | None = None
