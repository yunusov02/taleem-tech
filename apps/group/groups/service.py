from sqlmodel import select
from apps.service import BaseService
from apps.dependencies import SessionDependency, CommonParametersDependency

from apps.group.groups.models import Group, GroupTimes
from apps.group.groups.schemas import (
    GroupReadSchema,
    GroupUpdateSchema,
    GroupCreateSchema,
    GroupTimesReadSchema,
    GroupTimesCreateSchema,
    GroupTimesUpdateSchema,
)


class GroupService(BaseService[Group, GroupCreateSchema, GroupUpdateSchema]):
    model = Group
        


class GroupTimesService(
    BaseService[GroupTimes, GroupTimesCreateSchema, GroupTimesUpdateSchema]
):
    model = GroupTimes

    @classmethod
    async def get_group_times(cls, group_id: str, sessoin: SessionDependency) -> list[GroupTimesReadSchema] | None:

        statement = select(GroupTimes).where(GroupTimes.group_id == group_id)

        group_times = await sessoin.exec(statement)

        return group_times.all()
    


