import uuid

from typing import Optional

from pydantic import BaseModel, Field

from apps.centre.schemas import CentreReadSchema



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


class CentreCourses(BaseModel):
    id: uuid.UUID
    name: str = Field(min_length=1, max_length=50)
    child_courses: list[CourseReadSchema] = []
