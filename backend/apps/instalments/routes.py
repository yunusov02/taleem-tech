from typing import Annotated

from fastapi import APIRouter, status

from apps.auth.permissions import Permission
from apps.auth.tenancy import TenantDependency, can, owned
from apps.instalments import service
from apps.instalments.schemas import PlanInput, PlanRead
from apps.instalments.state import read_plan
from apps.student.models import Student

# Under /students/{student_id}/instalments
instalments = APIRouter()

READ = can(Permission.PAYMENTS_READ)
AGREE = can(Permission.PRICES_MANAGE)
OwnedStudent = Annotated[Student, owned(Student, "student_id")]


@instalments.get("", response_model=PlanRead | None, dependencies=[READ])
async def get_instalments(student: OwnedStudent, tenant: TenantDependency):
    """The debt that is paid in parts now. Nothing: there is no agreement."""
    state = await read_plan(tenant.session, student.id)
    return state and service.describe(state)


@instalments.put("", response_model=PlanRead, dependencies=[AGREE])
async def agree_on_instalments(
    student: OwnedStudent, data: PlanInput, tenant: TenantDependency
):
    """Divides the debt, or a part of it, between days. An agreement that is there
    already is replaced."""
    await service.agree(tenant, student, data)
    state = await read_plan(tenant.session, student.id)
    return state and service.describe(state)


@instalments.delete("", status_code=status.HTTP_204_NO_CONTENT, dependencies=[AGREE])
async def give_up_instalments(student: OwnedStudent, tenant: TenantDependency) -> None:
    await service.give_up(tenant, student)
