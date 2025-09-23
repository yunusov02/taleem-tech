import uuid
from pydantic import BaseModel, Field
from typing import Optional


class CentreCreateSchema(BaseModel):
    name: str = Field(min_length=2, max_length=20)
    phone: Optional[str] = None
    description: Optional[str] = None


class CentreUpdateSchema(BaseModel):
    name: str = Field(min_length=2, max_length=20)
    phone: Optional[str] = None
    description: Optional[str] = None


class CentreReadSchema(BaseModel):
    id: uuid.UUID
    name: str
    phone: Optional[str] = None
    description: Optional[str] = None

