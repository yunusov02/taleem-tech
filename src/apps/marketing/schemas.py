import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from src.apps.branch.schemas import BranchOnlyReadSchema
from src.apps.course.schemas import CourseReadSchema
from src.apps.users.schemas import UserReadOnlySchema
from src.core.types import LeadSource, LeadStatus


class LeadBaseSchema(BaseModel):
    source: LeadSource
    phone_number: str
    name: str | None = None
    notes: str | None = None
    status: LeadStatus = LeadStatus.NEW
    invalid: bool = False
    lost: bool = False


class LeadReadSchema(LeadBaseSchema):
    id: uuid.UUID
    author: UserReadOnlySchema | None
    branch: BranchOnlyReadSchema
    course: CourseReadSchema | None

    model_config = ConfigDict(from_attributes=True)


class LeadCreateSchema(LeadBaseSchema):
    author_id: uuid.UUID
    branch_id: uuid.UUID
    course_id: uuid.UUID


class LeadUpdateSchema(BaseModel):
    source: LeadSource | None = None
    phone_number: str | None = None
    name: str | None = None
    notes: str | None = None
    status: LeadStatus | None = None
    course_id: uuid.UUID | None = None


class LeadLifeCycleBaseSchema(BaseModel):
    lead_id: uuid.UUID
    old_status: LeadStatus
    new_status: LeadStatus


class LeadLifeCycleCreateSchema(LeadLifeCycleBaseSchema):
    pass


class LeadLifeCycleReadSchema(LeadLifeCycleBaseSchema):
    id: uuid.UUID
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class LeadLifeCycleUpdateSchema(LeadLifeCycleBaseSchema):
    pass
