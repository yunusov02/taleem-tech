from fastapi import APIRouter, HTTPException, status

from src.apps.group.studentgroup.models import DiscountStudentGroup, StudentGroup
from src.apps.group.studentgroup.schemas import StudentGroupReadSchema
from src.apps.group.studentgroup.service import (
    DiscountStudentGroupService,
    StudentGroupService,
)
from src.core.dependencies import CommonParametersDependency, SessionDependency
from src.core.errors import ResourceNotFound

studentgroups = APIRouter()
# discountstudentgroup = APIRouter()


# This feature will be removed in production mode
@studentgroups.get("/", response_model=list[StudentGroupReadSchema])
async def get_all_studentgroups(
    session: SessionDependency, commons: CommonParametersDependency
) -> list[StudentGroupReadSchema]:
    studentgroups_data = await StudentGroupService.get_all(session, commons)

    return studentgroups_data


@studentgroups.get("/{studentgroup_id}", response_model=StudentGroupReadSchema)
async def get_studengroup_by_id(
    studengroup_id: str, session: SessionDependency
) -> StudentGroupReadSchema | None:

    st_group = await StudentGroupService.get_by_id(studengroup_id, session)

    if st_group is None:
        return ResourceNotFound("StudentGroup")

    return


@studentgroups.post(
    "/", response_model=StudentGroupReadSchema, status_code=status.HTTP_201_CREATED
)
async def create_studentgroup(
    st_group_data: StudentGroupReadSchema, session: SessionDependency
) -> StudentGroupReadSchema | None:
    st_group = await StudentGroupService.create(st_group_data, session)

    return st_group


@studentgroups.put(
    "/{group_id}", response_model=StudentGroupReadSchema, status_code=status.HTTP_200_OK
)
async def update_studentgroup(
    group_id: str, group_data: StudentGroupReadSchema, session: SessionDependency
) -> StudentGroupReadSchema | None:

    st_group_to_update = await StudentGroupService.update(group_id, group_data, session)

    if st_group_to_update is None:
        raise ResourceNotFound("Group")

    return st_group_to_update


@studentgroups.delete("/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_studentgroup(group_id: str, session: SessionDependency):

    st_group_to_delete = await StudentGroupService.delete(group_id, session)

    if st_group_to_delete is None:
        return ResourceNotFound("Group")

    return st_group_to_delete
