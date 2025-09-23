import uuid

from typing import Optional

from pydantic import BaseModel, Field


class CourseCreateSchema(BaseModel):
    name: str = Field(min_length=2, max_length=50)
    parent_id: uuid.UUID | None = None
    centre_id: uuid.UUID



class CourseUpdateSchema(BaseModel):
    name: str = Field(min_length=2, max_length=50)
    parent_id: Optional[uuid.UUID] = None


class CourseReadSchema(BaseModel):
    id: uuid.UUID
    name: str
    parent_id: uuid.UUID | None = None
    centre_id: uuid.UUID

