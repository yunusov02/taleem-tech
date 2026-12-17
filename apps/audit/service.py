"""Makes the audit log readable: the log itself holds only ids and raw values."""

import uuid
from collections.abc import Iterable
from typing import Any

from sqlalchemy import ARRAY, Uuid, cast, union_all
from sqlmodel import func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps.audit.models import AuditLog
from apps.auth.models import Membership, Role
from apps.branch.models import Branch
from apps.centre.models import CustomField
from apps.course.models import Course, Curriculum
from apps.enrollment.models import Discount, DiscountRule, Enrollment, Freeze
from apps.finance.models import ExpenseTemplate, Payroll, PayrollLine
from apps.group.models import Group, GroupTeacher, GroupTime, WaitlistEntry
from apps.hiring.models import Candidate, Vacancy
from apps.hr.models import SalaryRule
from apps.lessons.models import Holiday, Lesson, LessonAttendance
from apps.marketing.models import Campaign, Lead, LeadStage, LeadTask
from apps.payments.models import Payment
from apps.room.models import Room
from apps.student.models import Guardian, Student
from apps.users.models import User
from apps.work.models import Observation, StaffDocument, StaffLeave


def _names(ids: set[uuid.UUID]) -> Any:
    """What a person calls each of these rows, whatever table they are in."""
    # Sent once, not once for every table.
    wanted = select(func.unnest(cast(list(ids), ARRAY(Uuid))).column_valued("id")).cte(
        "wanted"
    )
    student = func.concat_ws(" ", Student.first_name, Student.last_name)
    person = func.concat_ws(" ", User.first_name, User.last_name)
    place = Enrollment.student_id == Student.id
    queries = [
        select(Student.id, student),
        select(User.id, person),
        select(Guardian.id, Guardian.full_name),
        select(CustomField.id, CustomField.label),
        select(Vacancy.id, Vacancy.title),
        *(
            select(model.id, model.name)
            for model in (
                Branch,
                Campaign,
                Candidate,
                Course,
                Curriculum,
                DiscountRule,
                ExpenseTemplate,
                Group,
                Holiday,
                Lead,
                LeadStage,
                Role,
                Room,
            )
        ),
        # Named after whom or what they belong to.
        select(Membership.id, person).join(User, User.id == Membership.user_id),
        *(
            select(model.id, person)
            .join(Membership, Membership.id == model.membership_id)
            .join(User, User.id == Membership.user_id)
            for model in (
                Payroll,
                SalaryRule,
                StaffDocument,
                StaffLeave,
                Observation,
            )
        ),
        select(PayrollLine.id, person)
        .join(Payroll, Payroll.id == PayrollLine.payroll_id)
        .join(Membership, Membership.id == Payroll.membership_id)
        .join(User, User.id == Membership.user_id),
        *(
            select(model.id, student).join(Student, Student.id == model.student_id)
            for model in (Payment, LessonAttendance, WaitlistEntry)
        ),
        select(Enrollment.id, func.concat(student, ", ", Group.name))
        .join(Student, place)
        .join(Group, Group.id == Enrollment.group_id),
        *(
            select(model.id, student)
            .join(Enrollment, Enrollment.id == model.enrollment_id)
            .join(Student, place)
            for model in (Discount, Freeze)
        ),
        *(
            select(model.id, Group.name).join(Group, Group.id == model.group_id)
            for model in (GroupTeacher, GroupTime, Lesson)
        ),
        select(LeadTask.id, Lead.name).join(Lead, Lead.id == LeadTask.lead_id),
    ]
    return union_all(
        *(
            query.where(query.selected_columns[0].in_(select(wanted.c.id)))
            for query in queries
        )
    )


def _references(values: dict[str, Any]) -> Iterable[uuid.UUID]:
    for key, value in values.items():
        if key.endswith("_id") and isinstance(value, str):
            try:
                yield uuid.UUID(value)
            except ValueError:
                continue  # an id of somebody else's system


async def with_names(
    session: AsyncSession, changes: list[AuditLog]
) -> list[dict[str, Any]]:
    mentioned = {
        change.id: {
            change.entity_id,
            *filter(None, [change.membership_id]),
            *_references(change.old),
            *_references(change.new),
        }
        for change in changes
    }
    ids = set().union(*mentioned.values())
    rows = (await session.execute(_names(ids))).all() if ids else []
    names = {row_id: name for row_id, name in rows if name}  # a lead may have none
    return [
        {
            **change.model_dump(),
            "name": names.get(change.entity_id),
            "staff_name": names.get(change.membership_id),
            "names": {
                str(key): names[key] for key in mentioned[change.id] if key in names
            },
        }
        for change in changes
    ]
