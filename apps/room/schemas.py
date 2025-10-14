import uuid
from pydantic import BaseModel, Field
from typing import Optional

from apps.branch.schemas import BranchOnlyReadSchema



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
