import uuid
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from src.apps.branch.schemas import BranchOnlyReadSchema


class RoomBaseSchema(BaseModel):
    name: str = Field(min_length=2, max_length=30)
    capacity: int | None = None


class RoomCreateSchema(RoomBaseSchema):
    branch_id: uuid.UUID


class RoomUpdateSchema(RoomBaseSchema):
    pass


class RoomReadSchema(RoomBaseSchema):
    id: uuid.UUID
    branch: BranchOnlyReadSchema


class RoomOnlyReadSchema(RoomBaseSchema):
    id: uuid.UUID

    model_config = ConfigDict(from_attributes=True)
