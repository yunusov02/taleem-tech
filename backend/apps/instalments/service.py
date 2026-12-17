from decimal import Decimal
from typing import Any

from sqlmodel import select

from apps import clock
from apps.auth.tenancy import Tenant
from apps.crud import save
from apps.enrollment.freezing import thaw
from apps.errors import ApiError, ErrorCode
from apps.instalments.models import InstalmentPart, InstalmentPlan
from apps.instalments.schemas import PlanInput
from apps.instalments.state import PlanState
from apps.payments.billing import get_balance
from apps.student.models import Student


def brief(state: PlanState) -> dict[str, Any]:
    part = state.next_part
    return {
        "state": state.state,
        "late": state.late,
        "next_on": part and part.due_on,
        "next_amount": part and part.left,
    }


def describe(state: PlanState) -> dict[str, Any]:
    return {
        **brief(state),
        "amount": state.plan.amount,
        "note": state.plan.note,
        "created_at": state.plan.created_at,
        "parts": [
            {"due_on": part.due_on, "amount": part.amount, "paid": part.paid}
            for part in state.parts
        ],
    }


async def agree(tenant: Tenant, student: Student, data: PlanInput) -> None:
    """A debt is divided. The places that were frozen for it are open again."""
    session = tenant.session
    # The lock: two people must not divide the same debt at once.
    await tenant.get(Student, student.id, lock=True)
    amount = sum((part.amount for part in data.parts), Decimal(0))
    if amount > -await get_balance(session, student.id):
        raise ApiError(ErrorCode.INSTALMENTS_TOO_LARGE)
    await _close(tenant, student)
    plan = InstalmentPlan(
        student_id=student.id, amount=amount, note=data.note, created_by_id=tenant.id
    )
    await save(session, plan, commit=False)
    parts = [
        InstalmentPart(plan_id=plan.id, **part.model_dump()) for part in data.parts
    ]
    await save(session, *parts, commit=False)
    await thaw(session, [student.id])
    await save(session)


async def give_up(tenant: Tenant, student: Student) -> None:
    """The whole debt is asked for again."""
    await _close(tenant, student)
    await save(tenant.session)


async def _close(tenant: Tenant, student: Student) -> None:
    statement = select(InstalmentPlan).where(
        InstalmentPlan.student_id == student.id, InstalmentPlan.closed_at.is_(None)
    )
    for plan in (await tenant.session.exec(statement)).all():
        plan.closed_at = clock.now()
        plan.closed_by_id = tenant.id
    await tenant.session.flush()
