from datetime import date
from sqlmodel import func, literal, select
from apps.branch.models import Branch
from apps.db.commands import custom_select
from apps.room.models import Room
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
    TimeTableSchema,
)
from apps.types import WeekDays
from apps.users.models import Users


class GroupService(BaseService[Group, GroupCreateSchema, GroupUpdateSchema]):
    model = Group

    @classmethod
    async def get_groups_by_current_day(
        cls,
        session: SessionDependency,
    ) -> list[Group] | None:
        
        statement = (
            custom_select(Group, None)
            .where(
                Group.id.in_(
                    select(GroupTimes.group_id)
                    .where(GroupTimes.week_days == cls.get_day())
                    .where(GroupTimes.deleted_at == None)
                )
            )
        )

        groups = await session.exec(statement)

        return groups.all(
    )


    @classmethod
    async def get_groups_by_branch(
        cls, 
        branch_id: str, 
        session: SessionDependency,
        commons: CommonParametersDependency,
        week_days: WeekDays | None = None
    ) -> list[GroupReadSchema] | None:
        

        if week_days is not None:
            statement = (
                custom_select(Group, commons, Group.branch_id == branch_id)
                .where(
                    Group.id.in_(
                        select(GroupTimes.group_id)
                        .where(GroupTimes.week_days == week_days)
                        .where(GroupTimes.deleted_at == None)
                    )
                )
            )
        else:
            statement = custom_select(Group, commons, Group.branch_id == branch_id)

        
        groups = await session.exec(statement)
        
        return groups.all()

    
    @classmethod
    async def get_groups_by_centre(
        cls,
        centre_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
        week_days: WeekDays | None = None
    ) -> list[GroupReadSchema] | None:
        
        if week_days is not None:
            statement = (
                custom_select(Group, commons)
                .join(Branch)
                .where(Branch.centre_id == centre_id)
                .where(
                    Group.id.in_(
                        select(GroupTimes.group_id)
                        .where(GroupTimes.week_days == week_days)
                        .where(GroupTimes.deleted_at == None)
                    )
                )
            )
        else:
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
        session: SessionDependency,
        day: WeekDays | None = None,
    ) -> list[TimeTableSchema]:
        
        day = cls.get_day() if day is None else day.value
        
        teacher_full_name = func.concat(
            func.coalesce(Users.first_name, ""),
            literal(" "),
            func.coalesce(Users.last_name, "")
        ).label("teacher_full_name")

        statement = (
            select(
                Group.id.label("group_id"),
                Group.name.label("group_name"),
                Group.teacher_id.label("teacher_id"),
                teacher_full_name,  # <- added here
                Room.id.label("room_id"),
                Room.name.label("room_name"),
                GroupTimes.start_time.label("start_time"),
                GroupTimes.end_time.label("end_time"),
                GroupTimes.week_days.label("week_days"),
            )
            .join(GroupTimes, GroupTimes.group_id == Group.id)
            .join(Room, Room.id == Group.room_id)
            .join(Users, Users.id == Group.teacher_id)
            .where(GroupTimes.week_days == day)
            .where(Group.branch_id == branch_id)
        )

        rows = await session.exec(statement)

        return rows.all()
    

    @classmethod
    async def get_groups_by_room_and_day(
        cls,
        branch_id: str,
        room_id: str,
        day: str,
        session: SessionDependency
    ) -> list[dict]:
        
        statement = (
            select(
                Group.name,
                GroupTimes.start_time,
                GroupTimes.end_time
            )
            .join(GroupTimes, GroupTimes.group_id == Group.id)
            .join(Room, Room.id == Group.room_id)
            .where(GroupTimes.week_days == day)
            .where(Group.branch_id == branch_id)
            .where(Room.id == room_id)
        )

        rows = await session.exec(statement)
        return rows.all()
    

    @classmethod
    async def get_groups_by_room(
        cls,
        room_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency
    ):
        
        statement = custom_select(Group, commons, Group.room_id == room_id)
        groups = await session.exec(statement)

        return groups.all()
    
    @classmethod
    async def get_groups_by_course(
        cls,
        course_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
    ):
        statement = custom_select(Group, commons, Group.course_id == course_id)
        groups = await session.exec(statement)

        return groups.all()
    

    @staticmethod    
    def get_day() -> str:
        today = date.today()
        day = today.strftime("%A").lower()

        return day

    
        
"""
select 
    group.name, 
    grouptimes.start_time, 
    grouptimes.end_time, 
    grouptimes.week_days
from group
join grouptimes on grouptimes.group_id = group.id
where group.branch_id = '1234' and grouptimes.week_days = 'monday'


"""


class GroupTimesService(
    BaseService[GroupTimes, GroupTimesCreateSchema, GroupTimesUpdateSchema]
):
    model = GroupTimes

    @classmethod
    async def get_group_times(cls, group_id: str, sessoin: SessionDependency) -> list[GroupTimesReadSchema] | None:

        statement = custom_select(GroupTimes, None, GroupTimes.group_id == group_id)

        group_times = await sessoin.exec(statement)

        return group_times.all()
    


