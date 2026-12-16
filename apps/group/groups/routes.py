from fastapi import APIRouter, status

from apps.auth.dependencies import OFFICE, OFFICE_AND_TEACHERS
from apps.auth.tenancy import OwnedGroup, OwnedGroupTimes, TenantDependency
from apps.branch.models import Branch
from apps.course.models import Course
from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.group.studentgroup.schemas import GroupStudentsOnlyReadSchema
from apps.group.studentgroup.service import StudentGroupService
from apps.lessons.schemas import GroupLessonAttendanceSchema
from apps.lessons.service import LessonsService
from apps.room.models import Room
from apps.users.models import Users

from .models import Group
from .schemas import (
    GroupCreateSchema,
    GroupDetailSchema,
    GroupReadSchema,
    GroupTimesCreateSchema,
    GroupTimesReadSchema,
    GroupTimesUpdateSchema,
    GroupUpdateSchema,
)
from .service import GroupService, GroupTimesService

groups = APIRouter()


@groups.get(
    "/", response_model=list[GroupReadSchema], dependencies=[OFFICE_AND_TEACHERS]
)
async def get_all_groups(
    session: SessionDependency,
    commons: CommonParametersDependency,
    tenant: TenantDependency,
):
    return await GroupService.get_all(session, commons, tenant.owns(Group))


@groups.get(
    "/{group_id}", response_model=GroupDetailSchema, dependencies=[OFFICE_AND_TEACHERS]
)
async def get_group_by_id(group: OwnedGroup, session: SessionDependency):
    times = await GroupTimesService.get_group_times(group.id, session)
    return GroupDetailSchema(
        **GroupReadSchema.model_validate(group).model_dump(exclude={"teacher"}),
        course=group.course,
        room=group.room,
        branch=group.branch,
        author=group.author,
        teacher=group.teacher,
        group_times=times,
    )


@groups.get(
    "/{group_id}/attendance",
    response_model=list[GroupLessonAttendanceSchema],
    response_model_by_alias=False,
    dependencies=[OFFICE_AND_TEACHERS],
)
async def get_group_attendance(group: OwnedGroup, session: SessionDependency):
    return await LessonsService.get_lessons_by_group(group.id, session)


@groups.get(
    "/{group_id}/students",
    response_model=list[GroupStudentsOnlyReadSchema],
    dependencies=[OFFICE_AND_TEACHERS],
)
async def get_group_students(
    group: OwnedGroup,
    session: SessionDependency,
    commons: CommonParametersDependency,
):
    return await StudentGroupService.get_group_students(group.id, session, commons)


@groups.get(
    "/{group_id}/times",
    response_model=list[GroupTimesReadSchema],
    dependencies=[OFFICE_AND_TEACHERS],
)
async def get_group_times(group: OwnedGroup, session: SessionDependency):
    return await GroupTimesService.get_group_times(group.id, session)


@groups.post(
    "/",
    response_model=GroupReadSchema,
    status_code=status.HTTP_201_CREATED,
    dependencies=[OFFICE],
)
async def create_group(
    group_data: GroupCreateSchema,
    session: SessionDependency,
    tenant: TenantDependency,
):
    await tenant.check(
        (Branch, group_data.branch_id),
        (Course, group_data.course_id),
        (Room, group_data.room_id),
        (Users, group_data.teacher_id),
    )
    group_data.author_id = tenant.user.id
    return await GroupService.create(group_data, session)


@groups.put("/{group_id}", response_model=GroupReadSchema, dependencies=[OFFICE])
async def update_group(
    group: OwnedGroup,
    group_data: GroupUpdateSchema,
    session: SessionDependency,
    tenant: TenantDependency,
):
    await tenant.check(
        (Course, group_data.course_id),
        (Room, group_data.room_id),
        (Users, group_data.teacher_id),
    )
    group_data.author_id = group.author_id
    return await GroupService.update(group.id, group_data, session)


@groups.delete(
    "/{group_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[OFFICE]
)
async def delete_group(group: OwnedGroup, session: SessionDependency) -> None:
    await GroupService.delete(group.id, session)


###   GroupTimes ###


@groups.post(
    "/times",
    response_model=GroupTimesReadSchema,
    status_code=status.HTTP_201_CREATED,
    dependencies=[OFFICE],
)
async def create_group_times(
    group_times_data: GroupTimesCreateSchema,
    session: SessionDependency,
    tenant: TenantDependency,
):
    await tenant.check((Group, group_times_data.group_id))
    return await GroupTimesService.create(group_times_data, session)


@groups.put(
    "/times/{group_times_id}",
    response_model=GroupTimesReadSchema,
    dependencies=[OFFICE],
)
async def update_group_times(
    group_times: OwnedGroupTimes,
    group_times_data: GroupTimesUpdateSchema,
    session: SessionDependency,
):
    return await GroupTimesService.update(group_times.id, group_times_data, session)


@groups.delete(
    "/times/{group_times_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[OFFICE],
)
async def delete_group_times(
    group_times: OwnedGroupTimes, session: SessionDependency
) -> None:
    await GroupTimesService.delete(group_times.id, session)
