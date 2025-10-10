import uuid
from pydantic import BaseModel

from apps.types import LeadSource, LeadStatus


class LeadBaseSchema(BaseModel):
    course_id: uuid.UUID
    status: LeadStatus
    source: LeadSource

    phone_number: str
    notes: str


class LeadReadSchema(LeadBaseSchema):
    id: uuid.UUID
    author_id: uuid.UUID
    branch_id: uuid.UUID


class LeadCreateSchema(LeadBaseSchema):
    author_id: uuid.UUID
    branch_id: uuid.UUID



class LeadUpdateSchema(LeadBaseSchema):
    pass


