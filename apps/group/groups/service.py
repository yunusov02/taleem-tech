from sqlmodel import select
from apps.branch.models import Branch
from apps.db.commands import custom_select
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
from apps.types import WeekDays


class GroupService(BaseService[Group, GroupCreateSchema, GroupUpdateSchema]):
    model = Group


    @classmethod
    async def get_groups_by_branch(
        cls, 
        branch_id: str, 
        session: SessionDependency,
        commons: CommonParametersDependency
    ) -> list[GroupReadSchema] | None:
        

        statement = custom_select(Group, commons, Group.branch_id == branch_id)
        
        groups = await session.exec(statement)
        
        return groups.all()

    
    @classmethod
    async def get_groups_by_centre(
        cls,
        centre_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
    ) -> list[GroupReadSchema] | None:
        
        statement = (
            custom_select(Group, commons)
            .join(Branch)
            .where(Branch.centre_id == centre_id)
        )

        groups = await session.exec(statement)

        return groups.all()

    

    @classmethod
    async def get_timetable(
        cls,
        branch_id: str,
        day: WeekDays,
        session: SessionDependency,
    ) -> list[Group]:
        
        print(day, day.value)
        
        statement = (
            custom_select(Group, None, Group.branch_id == branch_id)
            .join(GroupTimes, GroupTimes.group_id == Group.id)
            .where(GroupTimes.week_days == day.number)
        )

        groups = await session.exec(statement)
        return groups.all()
        



class GroupTimesService(
    BaseService[GroupTimes, GroupTimesCreateSchema, GroupTimesUpdateSchema]
):
    model = GroupTimes

    @classmethod
    async def get_group_times(cls, group_id: str, sessoin: SessionDependency) -> list[GroupTimesReadSchema] | None:

        statement = select(GroupTimes).where(GroupTimes.group_id == group_id)

        group_times = await sessoin.exec(statement)

        return group_times.all()
    


