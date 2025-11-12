import uuid

from sqlmodel import Field, Relationship, SQLModel
from ..db.basemodel import SoftDelete
from typing import List, Optional

# from .branchs import Branch
# from .subjects import Subject


class Centre(SoftDelete, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)

    name: str = Field(nullable=False, unique=True, min_length=2, max_length=20)
    phone: Optional[str] = Field(default=None)
    description: Optional[str] = Field(default=None)
    active: bool = Field(default=True, nullable=False)

    def __repr__(self):
        return f"<Centre: {self.name}>"


    def __str__(self):
        return self.name
    