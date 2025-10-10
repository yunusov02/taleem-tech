import uuid
from typing import Optional

from pydantic import BaseModel, Field


class BranchCreateSchema(BaseModel):
    name: str = Field(min_length=2, max_length=30)
    location: Optional[str] = None
    centre_id: uuid.UUID
    manager_id: uuid.UUID


class BranchUpdateSchema(BaseModel):
    name: str = Field(min_length=2, max_length=30)
    location: Optional[str] = None
    manager_id: uuid.UUID


class BranchReadSchema(BaseModel):
    id: uuid.UUID
    name: str
    location: Optional[str] = None
    centre_id: uuid.UUID
    manager_id: uuid.UUID
