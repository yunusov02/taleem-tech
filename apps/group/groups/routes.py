from fastapi import APIRouter, HTTPException, status

from apps.dependencies import SessionDependency, CommonParametersDependency


from apps.errors import ResourceNotFound
from apps.group.groups.models import Group, GroupTimes
from apps.group.studentgroup.schemas import StudentGroupOnlyReadSchema
from apps.group.groups.service import GroupService, GroupTimesService
from apps.group.groups.schemas import (
    GroupDetailSchema,
    GroupReadSchema,
    GroupCreateSchema,
    GroupUpdateSchema,
    GroupTimesReadSchema,
    GroupTimesCreateSchema,
    GroupTimesUpdateSchema,
)
from apps.group.studentgroup.service import StudentGroupService


groups = APIRouter()

# Will be removed in production mode
@groups.get("/", response_model=list[GroupReadSchema])
async def get_all_groups(
    session: SessionDependency, commons: CommonParametersDependency
) -> list[GroupReadSchema] | None:

    groups = await GroupService.get_all(session, commons)

    return groups


@groups.get("/{group_id}", response_model=GroupDetailSchema)
async def get_group_by_id(
    group_id: str,
    session: SessionDependency,
) -> GroupDetailSchema | None:

    group = await GroupService.get_by_id(group_id, session)

    if group is None:
        raise ResourceNotFound("Group")

    times = await GroupTimesService.get_group_times(group.id, session)
    response: GroupDetailSchema
    response = GroupDetailSchema(
        **GroupReadSchema.model_dump(group),
        course=group.course,
        room=group.room,
        branch=group.branch,
        author=group.author,
        teacher=group.teacher,
        group_times=[GroupTimesReadSchema.model_validate(time) for time in times]
    )
    return response


@groups.get('/{group_id}/attendance', status_code=status.HTTP_200_OK)
async def get_group_attendance(
    group_id: str,
    session: SessionDependency,
    commons: CommonParametersDependency
) -> dict:
    
    attendance = {"message": "This feature is coming soon."}

    return attendance


@groups.get("/{group_id}/students", response_model=list[StudentGroupOnlyReadSchema])
async def get_group_students(
    group_id: str,
    session: SessionDependency,
    commons: CommonParametersDependency
) -> list[StudentGroupOnlyReadSchema] | None:

    studentgroups = await StudentGroupService.get_group_students(group_id, session, commons)

    if not studentgroups:
        raise ResourceNotFound("StudentGroups")

    return [StudentGroupOnlyReadSchema.model_validate(sg) for sg in studentgroups]



@groups.get("/{group_id}/times", response_model=list[GroupTimesReadSchema])
async def get_group_times(group_id, session: SessionDependency) -> list[GroupTimesReadSchema] | None:
    
    group_times = await GroupTimesService.get_group_times(group_id, session)

    return group_times


@groups.post("/", response_model=GroupReadSchema, status_code=status.HTTP_201_CREATED)
async def create_group(
    group_data: GroupCreateSchema, session: SessionDependency
) -> GroupReadSchema | None:
    group = await GroupService.create(group_data, session)

    return group


@groups.put(
    "/{group_id}", response_model=GroupReadSchema, status_code=status.HTTP_200_OK
)
async def update_group(
    group_id: str, group_data: GroupUpdateSchema, session: SessionDependency
) -> GroupReadSchema | None:

    group_to_update = await GroupService.update(group_id, group_data, session)

    if group_to_update is None:
        raise ResourceNotFound("Group")

    return group_to_update


@groups.delete("/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_group(group_id: str, session: SessionDependency):

    group_to_delete = await GroupService.delete(group_id, session)

    if group_to_delete is None:
        return ResourceNotFound("Group")

    return group_to_delete


###   GroupTimes ###


@groups.post(
    "/times", response_model=GroupTimesReadSchema, status_code=status.HTTP_201_CREATED
)
async def create_group_times(
    group_times_data: GroupTimesCreateSchema, session: SessionDependency
) -> GroupReadSchema | None:

    grouptime = await GroupTimesService.create(group_times_data, session)

    return grouptime


@groups.put(
    "/times/{group_times_id}",
    response_model=GroupTimesUpdateSchema,
    status_code=status.HTTP_200_OK,
)
async def update_group_times(
    group_times_id: str, group_data: GroupUpdateSchema, session: SessionDependency
) -> GroupTimesReadSchema | None:

    group_times_to_update = await GroupTimesService.update(
        group_times_id, group_data, session
    )

    if group_times_to_update is None:
        raise ResourceNotFound("GroupTimes")

    return group_times_to_update


@groups.delete("/times/{group_times_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_group_times(group_times_id: str, session: SessionDependency):

    group_times_to_delete = await GroupTimesService.delete(group_times_id, session)

    if group_times_to_delete is None:
        return ResourceNotFound("GroupTimes")

    return group_times_to_delete

