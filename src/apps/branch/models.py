import uuid
from typing import Optional

from sqlmodel import Field, Relationship

from src.apps.centre.models import Centre
from src.apps.users.models import Users
from src.db.basemodel import SoftDelete


class Branch(SoftDelete, table=True):

    # uuid.UUID - Universally Unique Identifier

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    name: str = Field(nullable=False, min_length=2, max_length=30)
    location: Optional[str] = Field(default=None)

    centre_id: uuid.UUID = Field(foreign_key="centre.id")
    centre: Centre = Relationship(sa_relationship_kwargs={"lazy": "selectin"})

    manager_id: uuid.UUID = Field(foreign_key="users.id")
    manager: Users = Relationship(sa_relationship_kwargs={"lazy": "selectin"})

    # rooms: list["Room"] = Relationship(back_populates="rooms")

    def __repr__(self):
        return f"<Branch {self.name}>"
