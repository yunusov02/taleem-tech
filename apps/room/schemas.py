import uuid
from pydantic import BaseModel, Field
from typing import Optional


class RoomCreateSchema(BaseModel):
    name: str = Field(min_length=2, max_length=30)
    capacity: Optional[int] = None
    branch_id: uuid.UUID


class RoomUpdateSchema(BaseModel):
    name: str = Field(min_length=2, max_length=30)
    capacity: Optional[int] = None


class RoomReadSchema(BaseModel):
    id: uuid.UUID
    name: str
    capacity: Optional[int] = None
    branch_id: uuid.UUID

