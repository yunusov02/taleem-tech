from fastapi import APIRouter, status

from apps.auth.dependencies import OFFICE, OFFICE_AND_TEACHERS
from apps.auth.tenancy import OwnedStudentGroup, TenantDependency
from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.group.groups.models import Group
from apps.student.models import Student

from .models import StudentGroup
from .schemas import (
    StudentGroupCreateSchema,
    StudentGroupReadSchema,
    StudentGroupUpdateSchema,
)
from .service import StudentGroupService

studentgroups = APIRouter()


@studentgroups.get(
    "/",
    response_model=list[StudentGroupReadSchema],
    dependencies=[OFFICE_AND_TEACHERS],
)
async def get_all_studentgroups(
    session: SessionDependency,
    commons: CommonParametersDependency,
    tenant: TenantDependency,
):
    return await StudentGroupService.get_all(
        session, commons, tenant.owns(StudentGroup)
    )


@studentgroups.get(
    "/{studentgroup_id}",
    response_model=StudentGroupReadSchema,
    dependencies=[OFFICE_AND_TEACHERS],
)
async def get_studentgroup_by_id(studentgroup: OwnedStudentGroup):
    return studentgroup


@studentgroups.post(
    "/",
    response_model=StudentGroupReadSchema,
    status_code=status.HTTP_201_CREATED,
    dependencies=[OFFICE],
)
async def create_studentgroup(
    studentgroup_data: StudentGroupCreateSchema,
    session: SessionDependency,
    tenant: TenantDependency,
):
    await tenant.check(
        (Student, studentgroup_data.student_id), (Group, studentgroup_data.group_id)
    )
    studentgroup_data.author_id = tenant.user.id
    return await StudentGroupService.create(studentgroup_data, session)


@studentgroups.put(
    "/{studentgroup_id}", response_model=StudentGroupReadSchema, dependencies=[OFFICE]
)
async def update_studentgroup(
    studentgroup: OwnedStudentGroup,
    studentgroup_data: StudentGroupUpdateSchema,
    session: SessionDependency,
):
    return await StudentGroupService.update(
        studentgroup.id, studentgroup_data, session
    )


@studentgroups.delete(
    "/{studentgroup_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[OFFICE]
)
async def delete_studentgroup(
    studentgroup: OwnedStudentGroup, session: SessionDependency
) -> None:
    await StudentGroupService.delete(studentgroup.id, session)
