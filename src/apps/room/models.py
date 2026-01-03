import uuid

from sqlmodel import Field, Relationship

from src.apps.branch.models import Branch
from src.db.basemodel import SoftDelete


class Room(SoftDelete, table=True):

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    name: str = Field(nullable=False, min_length=2, max_length=30)
    capacity: int | None

    branch_id: uuid.UUID = Field(foreign_key="branch.id")
    branch: Branch = Relationship(sa_relationship_kwargs={"lazy": "selectin"})

    def __repr__(self):
        return f"<Room: {self.name}>"
