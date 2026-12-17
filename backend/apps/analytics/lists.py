"""The lists of the system as Excel files: for an accountant, for a meeting."""

import asyncio
import uuid
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import case
from sqlalchemy.orm import joinedload
from sqlmodel import func, select

from apps import clock
from apps.analytics.facts import CAME
from apps.analytics.table import Column, write_table
from apps.auth.models import Membership
from apps.auth.permissions import Permission
from apps.auth.tenancy import Tenant
from apps.branch.models import Branch
from apps.course.models import Course
from apps.documents.words import Language, name_of, say
from apps.enrollment.models import Enrollment
from apps.errors import ApiError, ErrorCode
from apps.finance.models import CashEntry
from apps.finance.report import get_groups, in_branch
from apps.group.models import Group
from apps.group.service import TAKES_PLACE
from apps.instalments.state import PlanState, read_plans
from apps.lessons.models import Lesson, LessonAttendance
from apps.marketing.models import Campaign, Lead, LeadStage
from apps.payments.billing import balance_of
from apps.payments.models import Payment
from apps.student.models import Guardian, Student, StudentGuardian
from apps.types import AttendanceStatus, ListKind, PaymentKind, PaymentStatus
from apps.users.models import User

MOST = 20_000  # rows: more is slow to make, and nobody reads it
Rows = list[Sequence[Any]]

MONEY = {"width": 15, "kind": "money", "is_summed": True}
COUNT = {"width": 11, "kind": "number"}
NAME = Column("O'quvchi", "Ученик", 28)
PHONE = Column("Telefon", "Телефон", 17)
BRANCH = Column("Filial", "Филиал", 18)
GROUP = Column("Guruh", "Группа", 22)
WHEN = Column("Sana", "Дата", 17, "moment")


@dataclass(frozen=True)
class Period:
    first: date
    last: date

    def has(self, moment: Any) -> list[Any]:
        return [
            moment >= clock.at(self.first),
            moment < clock.at(self.last + clock.DAY),
        ]


async def _fetch(tenant: Tenant, statement: Any) -> Rows:
    rows = (await tenant.session.execute(statement.limit(MOST + 1))).all()
    if len(rows) > MOST:
        raise ApiError(ErrorCode.TOO_MANY_ROWS, limit=MOST)
    return rows


def _groups_of(student_id: Any) -> Any:
    return (
        select(func.string_agg(Group.name, ", "))
        .join(Enrollment, Enrollment.group_id == Group.id)
        .where(
            Enrollment.student_id == student_id,
            Enrollment.deleted_at.is_(None),
            Enrollment.status.in_(TAKES_PLACE),
        )
        .correlate(Student)
        .scalar_subquery()
    )


def _parents_of(student_id: Any) -> Any:
    words = func.concat_ws(" ", Guardian.full_name, Guardian.phone_number)
    return (
        select(func.string_agg(words, ", "))
        .join(StudentGuardian, StudentGuardian.guardian_id == Guardian.id)
        .where(StudentGuardian.student_id == student_id, Guardian.deleted_at.is_(None))
        .correlate(Student)
        .scalar_subquery()
    )


# --- students -------------------------------------------------------------

STUDENTS = (
    Column("Kodi", "Код", 12),
    NAME,
    PHONE,
    Column("Ota-onasi", "Родители", 38),
    BRANCH,
    Column("Guruhlari", "Группы", 26),
    Column("Holati", "Статус", 14),
    Column("Tug'ilgan kuni", "Дата рождения", 14, "day"),
    Column("Qo'shilgan", "Добавлен", 14, "day"),
    Column("Balansi", "Баланс", **MONEY),
)


async def _students(tenant: Tenant, period: Period, language: Language) -> Rows:
    """All of them, whatever the period is."""
    statement = (
        tenant.select(
            Student,
            Branch.name,
            _parents_of(Student.id),
            _groups_of(Student.id),
            balance_of(Student.id),
        )
        .join(Branch, Branch.id == Student.branch_id)
        .order_by(Student.last_name, Student.first_name, Student.id)
    )
    return [
        (
            student.code,
            f"{student.last_name} {student.first_name}",
            student.phone_number,
            parents,
            branch,
            groups,
            name_of(student.status, language),
            student.birthday,
            clock.local_date(student.created_at),
            balance,
        )
        for student, branch, parents, groups, balance in await _fetch(tenant, statement)
    ]


DEBTORS = (
    NAME,
    PHONE,
    Column("Ota-onasi", "Родители", 38),
    BRANCH,
    Column("Guruhlari", "Группы", 26),
    Column("Qarzi", "Долг", **MONEY),
    Column("Oxirgi to'lov", "Последний платёж", 16, "day"),
    Column("Nasiya: kechikkan", "Рассрочка: просрочено", **MONEY),
    Column("Nasiya: keyingi kun", "Рассрочка: следующий день", 18, "day"),
)


def _promise(plan: PlanState | None) -> tuple[Decimal | None, date | None]:
    if plan is None:
        return None, None
    part = plan.next_part
    return plan.late or None, part and part.due_on


async def _debtors(tenant: Tenant, period: Period, language: Language) -> Rows:
    """As of today: the biggest debts first."""
    balance = balance_of(Student.id)
    paid_at = (
        select(func.max(Payment.paid_at))
        .where(
            Payment.student_id == Student.id,
            Payment.kind == PaymentKind.PAYMENT,
            Payment.status == PaymentStatus.APPROVED,
        )
        .correlate(Student)
        .scalar_subquery()
    )
    statement = (
        tenant.select(
            Student,
            Branch.name,
            _parents_of(Student.id),
            _groups_of(Student.id),
            balance,
            paid_at,
        )
        .join(Branch, Branch.id == Student.branch_id)
        .where(balance < 0)
        .order_by(balance, Student.id)
    )
    plans = await read_plans(tenant.session)
    return [
        (
            f"{student.last_name} {student.first_name}",
            student.phone_number,
            parents,
            branch,
            groups,
            -owes,
            paid and clock.local_date(paid),
            *_promise(plans.get(student.id)),
        )
        for student, branch, parents, groups, owes, paid in await _fetch(
            tenant, statement
        )
    ]


# --- money ----------------------------------------------------------------

PAYMENTS = (
    WHEN,
    NAME,
    BRANCH,
    Column("Turi", "Вид", 14),
    Column("To'lov turi", "Способ оплаты", 15),
    Column("Summa", "Сумма", **MONEY),
    Column("Qabul qildi", "Принял(а)", 24),
    Column("Izoh", "Комментарий", 34),
)


async def _payments(tenant: Tenant, period: Period, language: Language) -> Rows:
    """Cancelled ones are left out: the total is what the centre has received."""
    statement = (
        tenant.select(Payment, Branch.name)
        .join(Branch, Branch.id == Payment.branch_id)
        .where(
            Payment.status == PaymentStatus.APPROVED,
            *period.has(Payment.paid_at),
        )
        .options(
            joinedload(Payment.student),
            joinedload(Payment.created_by).joinedload(Membership.user),
        )
        .order_by(Payment.paid_at, Payment.id)
    )
    return [
        (
            payment.paid_at,
            f"{payment.student.last_name} {payment.student.first_name}",
            branch,
            name_of(payment.kind, language),
            name_of(payment.method, language),
            payment.amount * (-1 if payment.kind is PaymentKind.REFUND else 1),
            payment.created_by and payment.created_by.name,
            payment.comment,
        )
        for payment, branch in await _fetch(tenant, statement)
    ]


CASH = (
    WHEN,
    BRANCH,
    Column("Nima uchun", "Статья", 22),
    Column("To'lov turi", "Способ оплаты", 15),
    Column("Kirim", "Приход", **MONEY),
    Column("Chiqim", "Расход", **MONEY),
    Column("Izoh", "Комментарий", 40),
    Column("Yozdi", "Записал(а)", 24),
)


async def _cash(tenant: Tenant, period: Period, language: Language) -> Rows:
    statement = (
        tenant.select(CashEntry, Branch.name)
        .join(Branch, Branch.id == CashEntry.branch_id)
        .where(*period.has(CashEntry.occurred_at))
        .options(joinedload(CashEntry.created_by).joinedload(Membership.user))
        .order_by(CashEntry.occurred_at, CashEntry.id)
    )
    return [
        (
            entry.occurred_at,
            branch,
            name_of(entry.category, language),
            name_of(entry.method, language),
            entry.amount if entry.amount > 0 else None,
            -entry.amount if entry.amount < 0 else None,
            entry.description,
            entry.created_by and entry.created_by.name,
        )
        for entry, branch in await _fetch(tenant, statement)
    ]


# --- lessons --------------------------------------------------------------

ATTENDANCE = (
    GROUP,
    NAME,
    Column("Darslar", "Занятия", **COUNT),
    Column("Keldi", "Был(а)", **COUNT),
    Column("Kechikdi", "Опоздал(а)", **COUNT),
    Column("Kelmadi", "Не был(а)", **COUNT),
    Column("Sababli", "По причине", **COUNT),
    Column("Davomat", "Посещаемость", 14, "percent"),
)


async def _attendance(tenant: Tenant, period: Period, language: Language) -> Rows:
    number = {
        status: func.count(case((LessonAttendance.status == status, 1)))
        for status in AttendanceStatus
    }
    name = func.concat_ws(" ", Student.last_name, Student.first_name)
    statement = (
        select(Group.name, name, func.count(), *number.values())
        .select_from(LessonAttendance)
        .join(Lesson, Lesson.id == LessonAttendance.lesson_id)
        .join(Group, Group.id == Lesson.group_id)
        .join(Student, Student.id == LessonAttendance.student_id)
        .where(
            Lesson.deleted_at.is_(None),
            *period.has(Lesson.starts_at),
            *tenant.visible(Lesson),
        )
        .group_by(Group.id, Group.name, Student.id, name)
        .order_by(Group.name, name)
    )
    rows = []
    for group, student, total, *counts in await _fetch(tenant, statement):
        of = dict(zip(number, counts, strict=True))
        came = sum(of[status] for status in CAME)
        rows.append(
            (
                group,
                student,
                total,
                of[AttendanceStatus.PRESENT],
                of[AttendanceStatus.LATE],
                of[AttendanceStatus.ABSENT],
                of[AttendanceStatus.EXCUSED],
                came / total,
            )
        )
    return rows


GROUPS = (
    GROUP,
    Column("O'quvchilar", "Ученики", 13, "number"),
    Column("Darslar", "Занятия", **COUNT),
    Column("Daromad", "Доход", **MONEY),
    Column("O'qituvchi", "Преподаватель", **MONEY),
    Column("Umumiy xarajat", "Общие расходы", **MONEY),
    Column("Foyda", "Прибыль", **MONEY),
)


async def _groups(tenant: Tenant, period: Period, language: Language) -> Rows:
    """Of the month in which the period ends: they are counted by whole months."""
    month = clock.month_of(period.last)
    report = await get_groups(tenant, month, None)
    keys = ("name", "students", "lessons", "income", "teacher", "common", "profit")
    return [[row[key] for key in keys] for row in report["groups"]]


# --- leads ----------------------------------------------------------------

LEADS = (
    WHEN,
    Column("Ism", "Имя", 28),
    PHONE,
    Column("Qayerdan", "Источник", 16),
    Column("Reklama", "Реклама", 24),
    Column("Kurs", "Курс", 20),
    BRANCH,
    Column("Bosqich", "Этап", 18),
    Column("Mas'ul", "Ответственный", 24),
    Column("Izoh", "Комментарий", 40),
)


async def _leads(tenant: Tenant, period: Period, language: Language) -> Rows:
    person = func.concat_ws(" ", User.first_name, User.last_name)
    statement = (
        tenant.select(
            Lead, Campaign.name, Course.name, Branch.name, LeadStage.name, person
        )
        .join(Branch, Branch.id == Lead.branch_id)
        .join(LeadStage, LeadStage.id == Lead.stage_id)
        .outerjoin(Campaign, Campaign.id == Lead.campaign_id)
        .outerjoin(Course, Course.id == Lead.course_id)
        .outerjoin(Membership, Membership.id == Lead.assigned_to_id)
        .outerjoin(User, User.id == Membership.user_id)
        .where(*period.has(Lead.created_at))
        .order_by(Lead.created_at, Lead.id)
        .execution_options(include_deleted=True)
        .where(Lead.deleted_at.is_(None))
    )
    return [
        (
            lead.created_at,
            lead.name,
            lead.phone_number,
            name_of(lead.source, language),
            campaign,
            course,
            branch,
            stage,
            staff,
            lead.notes,
        )
        for lead, campaign, course, branch, stage, staff in await _fetch(
            tenant, statement
        )
    ]


# --- all of them ----------------------------------------------------------


@dataclass(frozen=True)
class List:
    permission: Permission
    columns: tuple[Column, ...]
    read: Callable[[Tenant, Period, Language], Awaitable[Rows]]


LISTS = {
    # Phone numbers of everybody at once are not for teachers.
    ListKind.STUDENTS: List(Permission.STUDENTS_MANAGE, STUDENTS, _students),
    ListKind.DEBTORS: List(Permission.PAYMENTS_READ, DEBTORS, _debtors),
    ListKind.PAYMENTS: List(Permission.PAYMENTS_READ, PAYMENTS, _payments),
    ListKind.ATTENDANCE: List(Permission.GROUPS_READ, ATTENDANCE, _attendance),
    ListKind.LEADS: List(Permission.LEADS_READ, LEADS, _leads),
    ListKind.CASH: List(Permission.FINANCE_READ, CASH, _cash),
    ListKind.GROUPS: List(Permission.FINANCE_READ, GROUPS, _groups),
}


async def make_list(
    tenant: Tenant,
    kind: ListKind,
    period: Period,
    branch_id: uuid.UUID | None,
    language: Language,
) -> bytes:
    asked = LISTS[kind]
    tenant.require(asked.permission)
    tenant = await in_branch(tenant, branch_id)
    rows = await asked.read(tenant, period, language)
    title = say(f"list_{kind.value}", language)
    # Thousands of rows take a second, and others must not wait for it.
    return await asyncio.to_thread(write_table, title, asked.columns, rows, language)
