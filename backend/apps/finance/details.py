"""Where the pay of a person comes from: for finance, and for the person themselves."""

import uuid
from datetime import date
from typing import Any

from sqlmodel import func, select

from apps.auth.tenancy import Tenant
from apps.finance.models import Payroll
from apps.finance.pay import TEACHER, calculate
from apps.finance.payroll import WITH_LINES
from apps.lessons.models import Lesson
from apps.lessons.service import is_unmarked
from apps.payments.billing import in_period
from apps.student.models import Student


async def get_details(
    tenant: Tenant, staff_id: uuid.UUID, month: date
) -> dict[str, Any]:
    session = tenant.session
    statement = select(Payroll).options(*WITH_LINES)
    statement = statement.where(
        Payroll.membership_id == staff_id, Payroll.period == month
    )
    payroll = (await session.exec(statement)).unique().first()
    earnings = await calculate(session, month, [staff_id])
    ids = {student_id for earning in earnings for student_id in earning.students}
    names: dict[uuid.UUID, str] = {}
    if ids:
        people = select(Student).where(Student.id.in_(ids))
        people = people.execution_options(include_deleted=True)
        names = {student.id: student.name for student in await session.exec(people)}
    unmarked = select(func.count(Lesson.id)).where(
        TEACHER == staff_id,
        Lesson.deleted_at.is_(None),
        *is_unmarked(),
        *in_period(month),
    )
    return {
        "period": month,
        "payroll": payroll,
        "unmarked": (await session.exec(unmarked)).one(),
        "earnings": [
            {
                "rule": earning.rule,
                "group": earning.group,
                "quantity": round(earning.quantity, 2),
                "amount": earning.amount,
                "lessons": [
                    {**vars(row), "amount": round(row.amount, 2)}
                    for row in earning.lessons
                ],
                "students": sorted(
                    (
                        {"name": names[student_id], "amount": round(amount, 2)}
                        for student_id, amount in earning.students.items()
                    ),
                    key=lambda row: row["name"],
                ),
            }
            for earning in earnings
        ],
    }
