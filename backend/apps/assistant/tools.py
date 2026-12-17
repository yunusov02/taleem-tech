"""The tools themselves. Their texts are read by an AI, not only by programmers.

Nothing here counts anything new: every number is the one that a page of Tizm shows.
Telephone numbers, addresses, documents and notes are never told.
"""

import re
import uuid
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from pydantic import Field
from sqlalchemy import ColumnElement
from sqlalchemy.orm import joinedload
from sqlmodel import func, select

from apps import clock
from apps.analytics import risk
from apps.analytics.forecast import get_forecast
from apps.analytics.marketing import get_marketing
from apps.analytics.schemas import Forecast, Marketing, Risks, StudentAnalysis
from apps.analytics.students import get_students
from apps.assistant.registry import Arguments, ToolError, tool
from apps.auth.models import Membership
from apps.auth.permissions import Permission
from apps.auth.tenancy import Tenant
from apps.branch.models import Branch
from apps.crud import _PageParameters as PageOf
from apps.crud import paginate
from apps.dashboard.overview import get_overview
from apps.dashboard.schemas import Dashboard, Overview
from apps.dashboard.service import get_dashboard
from apps.enrollment.models import Enrollment
from apps.finance.models import CashEntry
from apps.finance.report import get_groups, get_profit
from apps.finance.schemas import GroupProfits, ProfitRead
from apps.finance.service import get_summary
from apps.group.models import Group
from apps.group.routes import get_group, get_journal, list_groups
from apps.hr.service import WITH_DETAILS as WITH_ROLES
from apps.instalments.service import brief
from apps.instalments.state import read_plans
from apps.lessons.models import Lesson, LessonAttendance
from apps.lessons.routes import list_lessons
from apps.lessons.schemas import LessonRead
from apps.marketing.service import get_funnel
from apps.payments.billing import balance_of
from apps.payments.models import Payment
from apps.payments.service import WITH_DETAILS as WITH_PEOPLE
from apps.student.models import Student
from apps.study.models import Exam, ExamResult
from apps.types import (
    GroupStatus,
    LessonStatus,
    PaymentKind,
    PaymentMethod,
    PaymentStatus,
    StudentStatus,
    Weekday,
)
from apps.users.models import User
from apps.work.kpi import read_kpi

P = Permission
ROWS = 30
CANDIDATES = 10
RECENT = timedelta(days=60)
LONGEST = timedelta(days=366)

Branches = Field(default=None, description="Name of a branch. Left out: all of them.")
Months = Field(
    default=None,
    description="First day of the month, YYYY-MM-01. Left out: this month.",
)
From = Field(default=None, description="First day. Left out: the first of this month.")
Until = Field(default=None, description="Last day, included. Left out: today.")
Most = Field(default=ROWS, ge=1, le=100, description="The most rows to return.")


# --- finding what is meant ------------------------------------------------


def _like(words: str, *columns: Any) -> list[ColumnElement[bool]]:
    """Every word occurs, in any order.

    Uzbek letters are typed with five different apostrophes: any of them will do.
    """
    conditions = []
    for word in words.split():
        pattern = re.sub(r"([\\%_])", r"\\\1", word)
        pattern = re.sub("['`‘’ʻʼ]", "_", pattern)
        text = columns[0]
        for column in columns[1:]:
            text = text + " " + column
        conditions.append(text.ilike(f"%{pattern}%", escape="\\"))
    return conditions


def _same(one: str, other: str) -> bool:
    def simple(text: str) -> str:
        return re.sub("['`‘’ʻʼ]", "'", " ".join(text.split())).casefold()

    return simple(one) == simple(other)


def _choose(what: str, asked: str, rows: list[Any], label: Any) -> Any:
    """The one that is meant. Otherwise the AI is told what there is to choose from."""
    exact = [row for row in rows if _same(row.name, asked)]
    found = exact if len(exact) == 1 else rows
    if len(found) == 1:
        return found[0]
    if not found:
        raise ToolError(f"There is no {what} called {asked!r}. Check the spelling.")
    names = "; ".join(label(row) for row in found[:CANDIDATES])
    raise ToolError(
        f"More than one {what} is called {asked!r}. Choose one of them or ask: {names}"
    )


async def _branch(tenant: Tenant, name: str | None) -> uuid.UUID | None:
    if not name:
        return None
    rows = list(
        await tenant.session.exec(
            tenant.select(Branch).where(*_like(name, Branch.name))
        )
    )
    if not rows:
        every = await tenant.session.exec(tenant.select(Branch).order_by(Branch.name))
        names = "; ".join(branch.name for branch in every)
        raise ToolError(
            f"There is no branch called {name!r}. The branches are: {names}"
        )
    return _choose("branch", name, rows, lambda branch: branch.name).id


async def _group(tenant: Tenant, name: str) -> Group:
    statement = (
        tenant.select(Group)
        .where(*_like(name, Group.name))
        .options(joinedload(Group.branch))
        .order_by(Group.status, Group.name)
        .limit(50)
    )
    rows = list(await tenant.session.exec(statement))
    # An old group of the same name is rarely the one that is meant.
    active = [row for row in rows if row.status is GroupStatus.ACTIVE]
    if len([row for row in active if _same(row.name, name)]) == 1:
        rows = active
    return _choose(
        "group",
        name,
        rows,
        lambda row: f"{row.name} ({row.branch.name}, {row.status.value})",
    )


async def _student(tenant: Tenant, asked: str) -> Student:
    by_code = tenant.select(Student).where(func.lower(Student.code) == asked.lower())
    if row := (await tenant.session.exec(by_code)).first():
        return row
    statement = (
        tenant.select(Student)
        .where(*_like(asked, Student.first_name, Student.last_name))
        .options(joinedload(Student.branch))
        .order_by(Student.first_name, Student.last_name)
        .limit(50)
    )
    rows = list(await tenant.session.exec(statement))
    return _choose(
        "student",
        asked,
        rows,
        lambda row: f"{row.name} (code {row.code}, {row.branch.name})",
    )


def _period(args: Any) -> tuple[date, date]:
    last = args.day_to or clock.today()
    first = args.day_from or clock.month_of(last)
    if first > last:
        raise ToolError("`day_from` is later than `day_to`.")
    if last - first > LONGEST:
        raise ToolError("The period is longer than a year. Ask for a shorter one.")
    return first, last


def _month(args: Any) -> date:
    return clock.month_of(args.month or clock.today())


# --- today and the month --------------------------------------------------


class ByBranch(Arguments):
    branch: str | None = Branches


@tool()
async def today(tenant: Tenant, args: ByBranch) -> dict[str, Any]:
    """The state of the centre right now: students, today's lessons, money received
    today and this month, the sum of debts, leads, missed calls. Only the parts that
    this person may see. Start here for general questions like "how are things"."""
    told = await get_dashboard(tenant, await _branch(tenant, args.branch))
    return {**Dashboard.model_validate(told).model_dump(), "page": "/today"}


@tool(P.FINANCE_READ)
async def month_overview(tenant: Tenant, args: ByBranch) -> dict[str, Any]:
    """This month against the last one: money received (also for every branch, up to the
    same day of the month), attendance, debts, students who have missed the last three
    lessons, and groups that are nearly empty. Good for comparing branches."""
    told = await get_overview(tenant, await _branch(tenant, args.branch))
    page = Overview.model_validate(told).model_dump()
    # Sums of every single day: only a graph needs them.
    page["received"] = page["received"][-1]
    day = min(len(told["received"]), len(told["received_before"]))
    page["received_before_whole_month"] = page["received_before"][-1]
    page["received_before_same_day"] = page["received_before"][day - 1]
    del page["received_before"]
    return {**page, "page": "/overview"}


# --- students -------------------------------------------------------------


class StudentSearch(Arguments):
    name: str | None = Field(
        default=None,
        max_length=100,
        description="Part of the name, in Latin letters. Left out: everybody.",
    )
    branch: str | None = Branches
    group: str | None = Field(default=None, description="Only students of this group.")
    status: StudentStatus | None = None
    limit: int = Most


@tool(P.STUDENTS_READ)
async def find_students(tenant: Tenant, args: StudentSearch) -> dict[str, Any]:
    """A list of students, the newest first, with the number of all that match. `code`
    tells apart people of the same name: use it to ask for one student."""
    conditions = await _where(tenant, args.branch, args.group)
    conditions += _like(args.name or "", Student.first_name, Student.last_name)
    if args.status:
        conditions.append(Student.status == args.status)
    newest = Student.created_at.desc()
    return {
        **await _list_students(tenant, conditions, newest, args.limit),
        "page": "/students",
    }


class Debtors(Arguments):
    branch: str | None = Branches
    group: str | None = Field(default=None, description="Only students of this group.")
    limit: int = Most


@tool(P.STUDENTS_READ, P.PAYMENTS_READ)
async def debtors(tenant: Tenant, args: Debtors) -> dict[str, Any]:
    """Students who owe money, the largest debt first, and how much all of them owe
    together. A debt is a balance below zero. `instalments`: it was agreed that the debt
    is paid in parts; `late` of it should have been paid already."""
    balance = balance_of(Student.id)
    conditions = [balance < 0, *await _where(tenant, args.branch, args.group)]
    owed = (
        select(func.coalesce(-func.sum(balance), 0))
        .select_from(Student)
        .where(Student.deleted_at.is_(None), *tenant.visible(Student), *conditions)
    )
    found = await _list_students(tenant, conditions, balance, args.limit)
    plans = {
        state.plan.student.code: brief(state)
        for state in (await read_plans(tenant.session, with_students=True)).values()
        if state.plan.student  # somebody who was deleted has none
    }
    for student in found["students"]:
        if plan := plans.get(student["code"]):
            student["instalments"] = plan
    return {
        "owed_by_all": await tenant.session.scalar(owed),
        **found,
        "page": "/debtors",
    }


async def _where(tenant: Tenant, branch: str | None, group: str | None) -> list[Any]:
    conditions = []
    if branch_id := await _branch(tenant, branch):
        conditions.append(Student.branch_id == branch_id)
    if group:
        members = select(Enrollment.student_id).where(
            Enrollment.group_id == (await _group(tenant, group)).id,
            Enrollment.deleted_at.is_(None),
        )
        conditions.append(Student.id.in_(members))
    return conditions


async def _list_students(
    tenant: Tenant, conditions: list[Any], order: Any, limit: int
) -> dict[str, Any]:
    statement = (
        tenant.select(Student, balance_of(Student.id).label("balance"))
        .where(*conditions)
        .options(joinedload(Student.branch))
    )
    page = PageOf(None, 0, limit)
    found = await paginate(tenant.session, statement, page, order, Student.id)
    sees_money = tenant.can(P.PAYMENTS_READ)
    return {
        "total": found["total"],
        "students": [
            {
                "name": student.name,
                "code": student.code,
                "branch": student.branch.name,
                "status": student.status,
                "balance": balance if sees_money else None,
            }
            for student, balance in found["items"]
        ],
    }


class OneStudent(Arguments):
    student: str = Field(
        max_length=100, description="The code of the student, or the name."
    )


@tool(P.STUDENTS_READ)
async def student(tenant: Tenant, args: OneStudent) -> dict[str, Any]:
    """Everything about one student: groups, how often they came in the last 60 days,
    the last lessons, exams, the balance and the last payments."""
    person = await tenant.get(
        Student, (await _student(tenant, args.student)).id, joinedload(Student.branch)
    )
    session = tenant.session
    places = await session.exec(
        tenant.select(Enrollment)
        .where(Enrollment.student_id == person.id)
        .options(joinedload(Enrollment.group))
        .order_by(Enrollment.joined_on.desc())
        .limit(10)
    )
    lessons = list(
        await session.exec(
            select(LessonAttendance)
            .join(Lesson, Lesson.id == LessonAttendance.lesson_id)
            .where(
                LessonAttendance.student_id == person.id,
                Lesson.starts_at >= clock.now() - RECENT,
                *tenant.visible(Lesson),
            )
            .options(joinedload(LessonAttendance.lesson).joinedload(Lesson.group))
            .order_by(Lesson.starts_at.desc())
        )
    )
    exams = await session.exec(
        select(ExamResult)
        .join(Exam, Exam.id == ExamResult.exam_id)
        .where(
            ExamResult.student_id == person.id,
            Exam.deleted_at.is_(None),
            *tenant.visible(Exam),
        )
        .options(joinedload(ExamResult.exam))
        .order_by(Exam.held_on.desc())
        .limit(5)
    )
    told: dict[str, Any] = {
        "name": person.name,
        "code": person.code,
        "status": person.status,
        "branch": person.branch.name,
        "since": clock.local_date(person.created_at),
        "groups": [
            {
                "group": place.group.name,
                "status": place.status,
                "joined_on": place.joined_on,
                "left_on": place.left_on,
                "left_reason": place.left_reason,
            }
            for place in places
        ],
        "attendance_60_days": Counter(row.status.value for row in lessons),
        "last_lessons": [
            {
                "at": row.lesson.starts_at,
                "group": row.lesson.group.name,
                "status": row.status,
                "grade": row.grade,
            }
            for row in lessons[:10]
        ],
        "exams": [
            {
                "exam": row.exam.name,
                "held_on": row.exam.held_on,
                "score": row.score,
                "out_of": row.exam.max_score,
                "level": row.level,
            }
            for row in exams
        ],
        "page": f"/students/{person.id}",
    }
    if tenant.can(P.PAYMENTS_READ):
        told["balance"] = await session.scalar(select(balance_of(person.id)))
        paid = await session.exec(
            select(Payment)
            .where(Payment.student_id == person.id)
            .order_by(Payment.paid_at.desc())
            .limit(5)
        )
        told["last_payments"] = [
            {
                "at": payment.paid_at,
                "amount": payment.amount,
                "kind": payment.kind,
                "method": payment.method,
                "status": payment.status,
            }
            for payment in paid
        ]
    return told


@tool(P.STUDENTS_READ)
async def students_at_risk(tenant: Tenant, args: ByBranch) -> dict[str, Any]:
    """Students who may leave soon and why: missed lessons, falling attendance, a debt,
    low grades. `value` of a reason is a number of lessons, days, percent or so'm,
    depending on the reason. `is_quiet`: somebody has just spoken with the family.
    `chance`: percent, only where enough students have left to learn from. `check`: the
    same list some months ago: how many were on it (listed), how many have left since
    (left), and how many of those who left had been on it (caught)."""
    branch_id = await _branch(tenant, args.branch)
    found = await risk.get_risks(tenant, branch_id, with_quiet=True)
    told = Risks.model_validate(found).model_dump()
    told["students"] = [
        {
            key: row[key]
            for key in ("student", "groups", "chance", "is_high", "is_quiet")
        }
        | {"reasons": {each["reason"]: each["value"] for each in row["reasons"]}}
        for row in told["students"][:ROWS]
    ]
    return {**told, "page": "/analytics?tab=risks"}


@tool(P.FINANCE_READ)
async def student_flow(tenant: Tenant, args: ByBranch) -> dict[str, Any]:
    """How many students came and left in every month, how long they stay, how much one
    of them brings (lifetime). Cohorts: of those who began in a month, how many were
    still there at the end of the same month, of the next one, and so on."""
    told = await get_students(tenant, await _branch(tenant, args.branch))
    page = StudentAnalysis.model_validate(told).model_dump()
    return {**page, "page": "/analytics"}


# --- groups and lessons ---------------------------------------------------


class GroupSearch(Arguments):
    name: str | None = Field(default=None, description="Part of the name.")
    branch: str | None = Branches
    teacher: str | None = Field(default=None, description="Name of the teacher.")
    status: GroupStatus | None = Field(
        default=None, description="`active`: the ones that study now. Left out: all."
    )
    weekday: Weekday | None = Field(
        default=None, description="Only groups with a lesson on this day of the week."
    )
    limit: int = Most


@tool(P.GROUPS_READ)
async def find_groups(tenant: Tenant, args: GroupSearch) -> dict[str, Any]:
    """Groups with the course, the teacher, the price and the number of students and
    places. Use `group` for the timetable and the students of one group."""
    teacher_id = None
    if args.teacher:
        teacher_id = (await _colleague(tenant, args.teacher)).id
    found = await list_groups(
        tenant,
        PageOf(args.name, 0, args.limit),
        branch_id=await _branch(tenant, args.branch),
        teacher_id=teacher_id,
        status=args.status,
        weekday=args.weekday,
    )
    counted = await tenant.session.exec(
        select(Enrollment.group_id, func.count())
        .where(
            Enrollment.group_id.in_([group.id for group in found["items"]]),
            Enrollment.status.in_(risk.TAKES_PLACE),
            Enrollment.deleted_at.is_(None),
        )
        .group_by(Enrollment.group_id)
    )
    students = dict(counted.all())
    return {
        "total": found["total"],
        "groups": [
            {
                "name": group.name,
                "status": group.status,
                "branch": group.branch.name,
                "course": group.course.name,
                "teacher": group.teacher.name if group.teacher else None,
                "students": students.get(group.id, 0),
                "places": group.max_students,
                "price": group.price,
                "price_type": group.price_type,
                "started_on": group.started_on,
                "ends_on": group.ends_on,
            }
            for group in found["items"]
        ],
        "page": "/groups",
    }


async def _colleague(tenant: Tenant, name: str) -> Membership:
    """Anybody may know who works here, as in the lists to choose a teacher from."""
    rows = await tenant.session.exec(
        tenant.select(Membership)
        .join(User, User.id == Membership.user_id)
        .where(Membership.is_active, *_like(name, User.first_name, User.last_name))
        .options(joinedload(Membership.user))
        .limit(50)
    )
    return _choose("person", name, list(rows), lambda row: row.name)


class OneGroup(Arguments):
    group: str = Field(max_length=100, description="Name of the group.")
    month: date | None = Field(
        default=None,
        description="Attendance of this month, YYYY-MM-01. Left out: this month.",
    )


@tool(P.GROUPS_READ)
async def group(tenant: Tenant, args: OneGroup) -> dict[str, Any]:
    """One group: timetable, teacher, price, and its students with how often each of
    them came in the month and, if it may be seen, the balance."""
    row = await _group(tenant, args.group)
    detail = await get_group(row, tenant)
    journal = await get_journal(row, tenant, _month(args))
    marks: dict[uuid.UUID, Counter] = defaultdict(Counter)
    for lesson in journal["lessons"]:
        for mark in lesson.attendance:
            marks[mark.student_id][mark.status.value] += 1
    balances: dict[uuid.UUID, Decimal] = {}
    if tenant.can(P.PAYMENTS_READ):
        ids = [student.id for student in journal["students"]]
        found = await tenant.session.exec(
            select(Student.id, balance_of(Student.id)).where(Student.id.in_(ids))
        )
        balances = dict(found.all())
    states = Counter(lesson.status.value for lesson in journal["lessons"])
    return {
        "name": detail.name,
        "status": detail.status,
        "branch": detail.branch.name,
        "course": detail.course.name,
        "teacher": detail.teacher.name if detail.teacher else None,
        "price": detail.price,
        "price_type": detail.price_type,
        "places": detail.max_students,
        "students_now": detail.students_count,
        "waiting_for_a_place": detail.waiting_count,
        "started_on": detail.started_on,
        "ends_on": detail.ends_on,
        "timetable": [
            {
                "day": time.weekday,
                "from": f"{time.start_time:%H:%M}",
                "to": f"{time.end_time:%H:%M}",
                "room": time.room.name if time.room else None,
            }
            for time in detail.times
        ],
        "month": _month(args),
        "lessons_in_month": states,
        "students": [
            {
                "name": student.name,
                "code": student.code,
                "attendance": marks[student.id],
                "balance": balances.get(student.id),
            }
            for student in journal["students"]
        ],
        "page": f"/groups/{row.id}",
    }


class LessonSearch(Arguments):
    day_from: date | None = Field(
        default=None, description="First day. Left out: today."
    )
    day_to: date | None = Field(
        default=None, description="Last day, included. Left out: the same as the first."
    )
    group: str | None = Field(default=None, description="Name of a group.")
    branch: str | None = Branches
    status: LessonStatus | None = None
    unmarked: bool = Field(
        default=False,
        description="Only lessons that are over but nobody has said who came. "
        "Then the days may be left out: all of them are returned.",
    )
    limit: int = Most


@tool(P.GROUPS_READ)
async def lessons(tenant: Tenant, args: LessonSearch) -> dict[str, Any]:
    """Lessons of one or more days in order of time: group, teacher, substitute, room,
    and why a lesson was cancelled."""
    first = args.day_from or args.day_to
    if first is None and not args.unmarked:
        first = clock.today()
    found = await list_lessons(
        tenant,
        PageOf(None, 0, args.limit),
        group_id=(await _group(tenant, args.group)).id if args.group else None,
        branch_id=await _branch(tenant, args.branch),
        status=args.status,
        day_from=first,
        day_to=args.day_to or first,
        unmarked=args.unmarked,
    )
    return {
        "total": found["total"],
        "lessons": [
            LessonRead.model_validate(lesson).model_dump() for lesson in found["items"]
        ],
        "page": "/lessons",
    }


# --- money ----------------------------------------------------------------


class PaymentSearch(Arguments):
    day_from: date | None = From
    day_to: date | None = Until
    branch: str | None = Branches
    method: PaymentMethod | None = None
    limit: int = Most


@tool(P.PAYMENTS_READ)
async def payments(tenant: Tenant, args: PaymentSearch) -> dict[str, Any]:
    """What students have paid in some days: the sum of every way to pay, refunds, and
    the last payments. Cancelled payments are left out."""
    first, last = _period(args)
    conditions = [
        Payment.paid_at >= clock.at(first),
        Payment.paid_at < clock.at(last + clock.DAY),
        Payment.status == PaymentStatus.APPROVED,
    ]
    if branch_id := await _branch(tenant, args.branch):
        conditions.append(Payment.branch_id == branch_id)
    if args.method:
        conditions.append(Payment.method == args.method)

    sums = await tenant.session.exec(
        select(Payment.kind, Payment.method, func.count(), func.sum(Payment.amount))
        .where(*tenant.visible(Payment), *conditions)
        .group_by(Payment.kind, Payment.method)
    )
    by_method: dict[str, dict[str, Any]] = {}
    total = Decimal(0)
    for kind, method, count, amount in sums:
        is_refund = kind is PaymentKind.REFUND
        part = by_method.setdefault(method.value, {})
        part["refunded" if is_refund else "paid"] = amount
        part["refunds" if is_refund else "payments"] = count
        total += -amount if is_refund else amount
    rows = await tenant.session.exec(
        tenant.select(Payment)
        .where(*conditions)
        .options(*WITH_PEOPLE)
        .order_by(Payment.paid_at.desc())
        .limit(args.limit)
    )
    return {
        "day_from": first,
        "day_to": last,
        "received_after_refunds": total,
        "by_method": by_method,
        "last": [
            {
                "at": row.paid_at,
                "student": row.student.name,
                "amount": row.amount,
                "kind": row.kind,
                "method": row.method,
                "taken_by": row.created_by.name if row.created_by else None,
            }
            for row in rows
        ],
        "page": "/payments",
    }


class CashPeriod(Arguments):
    day_from: date | None = From
    day_to: date | None = Until
    branch: str | None = Branches


@tool(P.FINANCE_READ)
async def cash(tenant: Tenant, args: CashPeriod) -> dict[str, Any]:
    """The cash book: what really came in and went out in some days, by category, and
    how much money there is now in every branch. For profit use `profit`."""
    first, last = _period(args)
    branch_id = await _branch(tenant, args.branch)
    conditions = [
        CashEntry.occurred_at >= clock.at(first),
        CashEntry.occurred_at < clock.at(last + clock.DAY),
    ]
    if branch_id:
        conditions.append(CashEntry.branch_id == branch_id)
    summary = await get_summary(tenant, conditions, branch_id)
    by_category = await tenant.session.exec(
        select(CashEntry.category, func.sum(CashEntry.amount))
        .where(*tenant.visible(CashEntry), *conditions)
        .group_by(CashEntry.category)
        .order_by(func.sum(CashEntry.amount))
    )
    names = await tenant.session.exec(tenant.select(Branch))
    branches = {branch.id: branch.name for branch in names}
    return {
        "day_from": first,
        "day_to": last,
        "income": summary["income"],
        "expense": summary["expense"],
        "by_category": dict(by_category.all()),
        "money_now": [
            {
                "branch": branches.get(row["branch_id"]),
                "kept_as": row["method"],
                "amount": row["amount"],
            }
            for row in summary["balances"]
        ],
        "page": "/finance",
    }


class MonthReport(Arguments):
    month: date | None = Months
    branch: str | None = Branches


@tool(P.FINANCE_READ)
async def profit(tenant: Tenant, args: MonthReport) -> dict[str, Any]:
    """Income, expenses and profit of a month, against the month before, the plan and
    the last months. Income is what the lessons of the month cost, whether paid or not:
    `student_payment`. `received` is what students have really paid. `common_salaries`:
    of one branch only, the pay that belongs to no branch and is not in its profit."""
    branch_id = await _branch(tenant, args.branch)
    told = await get_profit(tenant, _month(args), branch_id)
    page = ProfitRead.model_validate(told).model_dump()
    return {**page, "page": "/finance"}


@tool(P.FINANCE_READ, P.PAYROLL_READ)
async def group_profit(tenant: Tenant, args: MonthReport) -> dict[str, Any]:
    """Profit of every group in a month, the worst first: income from its lessons, the
    pay of the teacher, its part of common expenses."""
    branch_id = await _branch(tenant, args.branch)
    told = await get_groups(tenant, _month(args), branch_id)
    page = GroupProfits.model_validate(told).model_dump()
    page["total"] = len(page["groups"])
    page["groups"] = page["groups"][:100]
    return {**page, "page": "/finance"}


@tool(P.FINANCE_READ)
async def forecast(tenant: Tenant, args: ByBranch) -> dict[str, Any]:
    """What this month and the next one will bring: counted from the timetable, the
    prices and how many students usually come, leave and pay. It is an estimate."""
    told = await get_forecast(tenant, await _branch(tenant, args.branch))
    page = Forecast.model_validate(told).model_dump()
    return {**page, "page": "/analytics"}


# --- leads and advertising ------------------------------------------------


class Period(Arguments):
    day_from: date | None = From
    day_to: date | None = Until
    branch: str | None = Branches


@tool(P.LEADS_READ)
async def leads(tenant: Tenant, args: Period) -> dict[str, Any]:
    """The funnel of leads (people who have asked about the courses) that came in some
    days: how many have reached every stage, and how many are there now."""
    first, last = _period(args)
    rows = await get_funnel(tenant, await _branch(tenant, args.branch), first, last)
    return {
        "day_from": first,
        "day_to": last,
        "stages": [
            {
                "stage": row["stage"].name,
                "kind": row["stage"].kind,
                "reached": row["reached"],
                "now": row["now"],
            }
            for row in rows
        ],
        "page": "/leads",
    }


@tool(P.FINANCE_READ)
async def advertising(tenant: Tenant, args: Period) -> dict[str, Any]:
    """What advertising has cost and brought in some days: leads, trial lessons,
    students and money by campaign and by source. `per_student` is the cost of one new
    student, `lifetime` is what a student brings in the whole time. The numbers of a
    campaign are from its beginning until now, whatever the days are."""
    first, last = _period(args)
    branch_id = await _branch(tenant, args.branch)
    told = await get_marketing(tenant, first, last, branch_id)
    page = Marketing.model_validate(told).model_dump()
    return {"day_from": first, "day_to": last, **page, "page": "/analytics"}


# --- staff ----------------------------------------------------------------


class StaffSearch(Arguments):
    name: str | None = Field(default=None, description="Left out: everybody.")
    month: date | None = Months


@tool(P.STAFF_READ)
async def staff(tenant: Tenant, args: StaffSearch) -> dict[str, Any]:
    """People who work here, their roles and the results of their month: number of
    lessons, average mark of observed lessons (1-5), and in percent: attendance of their
    groups, students kept, lessons marked on the same day, homework given, exams,
    leads won, tasks done in time. `goals` are the goals of the centre."""
    people = await tenant.session.exec(
        tenant.select(Membership)
        .join(User, User.id == Membership.user_id)
        .where(
            Membership.is_active,
            *_like(args.name or "", User.first_name, User.last_name),
        )
        .options(*WITH_ROLES)
        .order_by(User.first_name, User.last_name)
        .limit(100)
    )
    results = await read_kpi(tenant, _month(args))
    values = {person.staff.id: person.values for person in results.people}
    return {
        "month": results.month,
        "goals": results.goals,
        "people": [
            {
                "name": person.name,
                "roles": [role.name for role in person.roles],
                "hired_on": person.hired_on,
                "results": values.get(person.id),
            }
            for person in people
        ],
        "page": "/staff",
    }
