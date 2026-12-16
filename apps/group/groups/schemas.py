import uuid
from datetime import datetime, time, date
from pydantic import BaseModel, ConfigDict, Field

from apps.branch.schemas import BranchOnlyReadSchema
from apps.course.schemas import ChildReadOnlyReadSchema, CourseReadSchema
from apps.room.schemas import RoomOnlyReadSchema
from apps.types import WeekDays, GroupPaymentTypes
from apps.users.schemas import UserReadOnlySchema


class GroupBaseSchema(BaseModel):
    name: str = Field(min_length=3, max_length=30)

    course_id: uuid.UUID
    room_id: uuid.UUID
    teacher_id: uuid.UUID
    author_id: uuid.UUID | None = None  # set by the server to the current user

    started_date: date | None = None
    end_date: date | None = None

    amount: int
    payment_type: GroupPaymentTypes


class GroupCreateSchema(GroupBaseSchema):
    branch_id: uuid.UUID


class GroupUpdateSchema(GroupBaseSchema):
    pass


class GroupReadSchema(BaseModel):
    id: uuid.UUID
    name: str = Field(min_length=3, max_length=30)
    started_date: date | None
    end_date: date | None
    amount: int
    payment_type: GroupPaymentTypes
    teacher: UserReadOnlySchema

    model_config = ConfigDict(from_attributes=True)



class GroupTimesBaseSchema(BaseModel):
    start_time: time
    end_time: time

    week_days: WeekDays


class GroupTimesReadSchema(GroupTimesBaseSchema):
    id: uuid.UUID
    group_id: uuid.UUID

    model_config = ConfigDict(from_attributes=True)


class GroupTimesCreateSchema(GroupTimesBaseSchema):
    group_id: uuid.UUID


class GroupTimesUpdateSchema(GroupTimesBaseSchema):
    pass

# ==============
# Group Detail
# ===============

class GroupDetailSchema(GroupReadSchema):
    course: ChildReadOnlyReadSchema
    room: RoomOnlyReadSchema
    branch: BranchOnlyReadSchema
    author: UserReadOnlySchema
    teacher: UserReadOnlySchema
    group_times:list[GroupTimesReadSchema]

    model_config = ConfigDict(from_attributes=True)


class GroupTimeTableSchema(BaseModel):
    name: str
    teacher: UserReadOnlySchema
    start_time: time | None
    end_time: time | None

    model_config = ConfigDict(from_attributes=True)


class TimeTableSchema(BaseModel):
    group_id: uuid.UUID
    group_name: str
    room_id: uuid.UUID
    room_name: str
    start_time: time
    end_time: time
    week_days: WeekDays

