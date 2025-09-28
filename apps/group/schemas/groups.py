import uuid
from datetime import datetime, time
from pydantic import BaseModel, Field

from apps.types import WeekDays, GroupPaymentTypes


class GroupBaseSchema(BaseModel):
    name: str = Field(min_length=3, max_length=30)

    course_id: uuid.UUID
    room_id: uuid.UUID
    teacher_id: uuid.UUID

    started_date: datetime | None
    end_date: datetime | None

    amount: int
    payment_type: GroupPaymentTypes


class GroupReadSchema(GroupBaseSchema):
    id: uuid.UUID
    branch_id: uuid.UUID


class GroupCreateSchema(GroupBaseSchema):
    branch_id: uuid.UUID


class GroupUpdateSchema(GroupBaseSchema):
    pass


class GroupTimesBaseSchema(BaseModel):
    start_time: time | None
    end_time: time | None

    week_days: WeekDays


class GroupTimesReadSchema(GroupTimesBaseSchema):
    id: uuid.UUID
    group_id: uuid.UUID


class GroupTimesCreateSchema(GroupTimesBaseSchema):
    group_id: uuid.UUID


class GroupTimesUpdateSchema(GroupTimesBaseSchema):
    pass
