import uuid
from pydantic import BaseModel, ConfigDict

from apps.branch.schemas import BranchOnlyReadSchema
from apps.course.schemas import CourseReadSchema
from apps.types import LeadSource, LeadStatus
from apps.users.schemas import UserReadOnlySchema


class LeadBaseSchema(BaseModel):
    course_id: uuid.UUID
    status: LeadStatus
    source: LeadSource

    phone_number: str
    notes: str


class LeadReadSchema(LeadBaseSchema):
    id: uuid.UUID
    author: UserReadOnlySchema | None
    branch: BranchOnlyReadSchema

    model_config = ConfigDict(from_attributes=True)


class LeadCreateSchema(LeadBaseSchema):
    author_id: uuid.UUID
    branch_id: uuid.UUID


class LeadUpdateSchema(LeadBaseSchema):
    pass
