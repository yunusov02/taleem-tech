import uuid
from typing import Annotated

from fastapi import APIRouter, status

from apps.auth.permissions import Permission
from apps.auth.tenancy import TenantDependency, can, owned
from apps.family.access import FamilyDependency
from apps.homes import service
from apps.homes.schemas import (
    FamilyHome,
    HomeInput,
    PlaceInput,
    StudentHomeRead,
    StudentMap,
)
from apps.student.models import Student

student_map = APIRouter()
homes = APIRouter()
family_homes = APIRouter()

READ = can(Permission.STUDENTS_MANAGE, Permission.LOCATIONS_READ)
MANAGE = can(Permission.STUDENTS_MANAGE)
OwnedStudent = Annotated[Student, owned(Student, "student_id")]


@student_map.get("", response_model=StudentMap, dependencies=[READ])
async def get_map(
    tenant: TenantDependency,
    branch_id: uuid.UUID | None = None,
    group_id: uuid.UUID | None = None,
):
    """Homes for those with `locations.read`, for the office how many live where."""
    return await service.get_map(tenant, branch_id, group_id)


@homes.get("/{student_id}/home", response_model=StudentHomeRead, dependencies=[READ])
async def get_home(student: OwnedStudent, tenant: TenantDependency):
    """The office sees whether there is a point, not where it is."""
    return await service.get_home(tenant, student)


@homes.put("/{student_id}/home", response_model=StudentHomeRead, dependencies=[MANAGE])
async def set_home(student: OwnedStudent, data: HomeInput, tenant: TenantDependency):
    """Somebody has agreed at the desk: the student, or a parent if it is a child."""
    await service.set_home(tenant, student, data)
    return await service.get_home(tenant, student)


@homes.delete(
    "/{student_id}/home",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[MANAGE],
)
async def forget_home(student: OwnedStudent, tenant: TenantDependency) -> None:
    """They do not agree any more. The point is erased, not hidden."""
    await service.forget(tenant.session, student.id)


# --- from Telegram --------------------------------------------------------


@family_homes.get("/students/{student_id}/home", response_model=FamilyHome)
async def get_family_home(student_id: uuid.UUID, family: FamilyDependency):
    return await service.get_family_home(family, student_id)


@family_homes.put("/students/{student_id}/home", response_model=FamilyHome)
async def send_home(student_id: uuid.UUID, data: PlaceInput, family: FamilyDependency):
    await service.send_family_home(family, student_id, data)
    return await service.get_family_home(family, student_id)


@family_homes.delete("/students/{student_id}/home", response_model=FamilyHome)
async def erase_home(student_id: uuid.UUID, family: FamilyDependency):
    """The child may do it too."""
    student = await family.enter(student_id)
    await service.forget(family.session, student.id)
    return await service.get_family_home(family, student_id)
