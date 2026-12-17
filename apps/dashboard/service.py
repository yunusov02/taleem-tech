"""The first page: what is going on today and what has been forgotten.

All numbers are subqueries of one statement, so the page costs the same for a centre
with ten students and with ten thousand.
"""

import uuid
from dataclasses import replace
from typing import Any

from sqlalchemy import ColumnElement, and_, case
from sqlmodel import SQLModel, func, select

from apps import clock
from apps.auth.permissions import Permission
from apps.auth.tenancy import Tenant
from apps.branch.models import Branch
from apps.calls.models import PhoneCall
from apps.enrollment.models import Enrollment
from apps.group.models import Group
from apps.group.service import TAKES_PLACE
from apps.lessons.models import Lesson
from apps.lessons.service import WITH_DETAILS, is_unmarked
from apps.marketing.models import Lead, LeadStage, LeadTask
from apps.payments.models import LedgerEntry, Payment
from apps.student.models import Student
from apps.types import (
    EnrollmentStatus,
    GroupStatus,
    LeadStageKind,
    LessonStatus,
    PaymentKind,
    PaymentStatus,
    StudentStatus,
)

OLDEST = 10


def _count(
    tenant: Tenant, model: type[SQLModel], *conditions: ColumnElement[bool]
) -> Any:
    return (
        select(func.count())
        .select_from(model)
        .where(model.deleted_at.is_(None), *tenant.visible(model), *conditions)
        .scalar_subquery()
    )


def _students(tenant: Tenant) -> dict[str, Any]:
    month = clock.month_of(clock.today())
    in_groups = select(Enrollment.student_id).where(
        Enrollment.deleted_at.is_(None), Enrollment.status.in_(TAKES_PLACE)
    )
    return {
        "studying": _count(tenant, Student, Student.id.in_(in_groups)),
        "without_group": _count(
            tenant,
            Student,
            Student.status == StudentStatus.ACTIVE,
            Student.id.not_in(in_groups),
        ),
        "joined_this_month": _count(
            tenant,
            Enrollment,
            Enrollment.joined_on >= month,
            Enrollment.transferred_from_id.is_(None),
        ),
        "left_this_month": _count(
            tenant,
            Enrollment,
            Enrollment.status == EnrollmentStatus.LEFT,
            Enrollment.left_on >= month,
        ),
    }


def _lessons(tenant: Tenant) -> dict[str, Any]:
    today = clock.today()
    is_today = and_(
        Lesson.starts_at >= clock.at(today),
        Lesson.starts_at < clock.at(today + clock.DAY),
    )
    cancelled = Lesson.status == LessonStatus.CANCELLED
    held = Lesson.status == LessonStatus.HELD
    return {
        "groups": _count(tenant, Group, Group.status == GroupStatus.ACTIVE),
        "today": _count(tenant, Lesson, is_today, ~cancelled),
        "held_today": _count(tenant, Lesson, is_today, held),
        "cancelled_today": _count(tenant, Lesson, is_today, cancelled),
        "unmarked": _count(tenant, Lesson, *is_unmarked()),
    }


def _money(tenant: Tenant) -> dict[str, Any]:
    def received(since) -> Any:
        is_refund = Payment.kind == PaymentKind.REFUND
        amount = case((is_refund, -Payment.amount), else_=Payment.amount)
        return (
            select(func.coalesce(func.sum(amount), 0))
            .where(
                *tenant.visible(Payment),
                Payment.status == PaymentStatus.APPROVED,
                Payment.paid_at >= clock.at(since),
            )
            .scalar_subquery()
        )

    # The same debt as in the list of debtors: of students, in all their groups.
    debts = (
        select(func.sum(LedgerEntry.amount).label("balance"))
        .join(Student, Student.id == LedgerEntry.student_id)
        .where(Student.deleted_at.is_(None), *tenant.visible(Student))
        .group_by(LedgerEntry.student_id)
        .having(func.sum(LedgerEntry.amount) < 0)
        .subquery()
    )
    today = clock.today()
    return {
        "received_today": received(today),
        "received_this_month": received(clock.month_of(today)),
        "debt": select(func.coalesce(-func.sum(debts.c.balance), 0)).scalar_subquery(),
        "debtors": select(func.count()).select_from(debts).scalar_subquery(),
    }


def _leads(tenant: Tenant) -> dict[str, Any]:
    today = clock.today()
    open_stages = select(LeadStage.id).where(LeadStage.kind == LeadStageKind.OPEN)
    existing = select(Lead.id).where(Lead.deleted_at.is_(None))
    due = (
        LeadTask.done_at.is_(None),
        LeadTask.due_at < clock.at(today + clock.DAY),
        LeadTask.lead_id.in_(existing),
    )
    return {
        "new_this_month": _count(
            tenant, Lead, Lead.created_at >= clock.at(clock.month_of(today))
        ),
        "open": _count(tenant, Lead, Lead.stage_id.in_(open_stages)),
        "tasks_due": _count(tenant, LeadTask, *due),
        "my_tasks_due": _count(
            tenant, LeadTask, *due, LeadTask.assigned_to_id == tenant.id
        ),
    }


def _calls(tenant: Tenant) -> dict[str, Any]:
    waiting = (
        select(func.count())
        .select_from(PhoneCall)
        .where(PhoneCall.needs_call_back, *tenant.visible(PhoneCall))
    )
    return {"to_call_back": waiting.scalar_subquery()}


PARTS = {
    "students": (Permission.STUDENTS_READ, _students),
    "lessons": (Permission.GROUPS_READ, _lessons),
    "money": (Permission.PAYMENTS_READ, _money),
    "leads": (Permission.LEADS_READ, _leads),
    "calls": (Permission.CALLS_READ, _calls),
}


async def read_numbers(tenant: Tenant, **more: dict[str, Any]) -> dict[str, dict]:
    """What this person may know. `more` is added to the part of the same name."""
    columns = {
        (part, name): value
        for part, (permission, numbers) in PARTS.items()
        if tenant.can(permission)
        for name, value in {**numbers(tenant), **more.get(part, {})}.items()
    }
    parts: dict[str, dict] = {}
    if columns:
        row = (await tenant.session.execute(select(*columns.values()))).one()
        for (part, name), value in zip(columns, row, strict=True):
            parts.setdefault(part, {})[name] = value
    return parts


async def get_dashboard(tenant: Tenant, branch_id: uuid.UUID | None) -> dict:
    if branch_id is not None:
        # As if this person worked only in this branch.
        await tenant.check((Branch, branch_id))
        tenant = replace(tenant, branch_ids=frozenset({branch_id}))

    page: dict[str, Any] = {"today": clock.today(), **await read_numbers(tenant)}
    if "lessons" in page:
        oldest = (
            tenant.select(Lesson)
            .where(*is_unmarked())
            .options(*WITH_DETAILS)
            .order_by(Lesson.starts_at, Lesson.id)
            .limit(OLDEST)
        )
        rows = (await tenant.session.exec(oldest)).all()
        page["lessons"]["oldest_unmarked"] = rows
    return page
