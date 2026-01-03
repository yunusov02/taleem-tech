import uuid
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from src.apps.centre.schemas import CentreReadSchema


class CourseBaseSchema(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    parent_id: uuid.UUID | None = None


class CourseCreateSchema(CourseBaseSchema):
    centre_id: uuid.UUID


class CourseUpdateSchema(CourseBaseSchema):
    pass


class CourseReadSchema(CourseBaseSchema):
    id: uuid.UUID
    centre: CentreReadSchema

    model_config = ConfigDict(from_attributes=True)


class ChildReadOnlyReadSchema(BaseModel):
    id: uuid.UUID
    name: str = Field(min_length=1, max_length=50)

    model_config = ConfigDict(from_attributes=True)


class CentreCourses(BaseModel):
    id: uuid.UUID
    name: str = Field(min_length=1, max_length=50)
    centre: CentreReadSchema
    childs: list[ChildReadOnlyReadSchema]

    model_config = ConfigDict(from_attributes=True)
