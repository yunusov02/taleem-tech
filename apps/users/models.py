import uuid
from sqlmodel import Field, Relationship
from apps.db.basemodel import SoftDelete
from apps.centre.models import Centre
from apps.types import PhoneNumberType, UserTypes


class Users(SoftDelete, table=True):
    id: uuid.UUID | None = Field(
        default_factory=uuid.uuid4, primary_key=True, nullable=False
    )

    first_name: str = Field(nullable=False, min_length=2, max_length=50)
    last_name: str = Field(nullable=False, min_length=2, max_length=50)

    username: str = Field(
        nullable=False, min_length=2, max_length=50, unique=True, index=True
    )
    password_hash: str

    email: str | None = Field(nullable=True, default=None)
    phone_number: PhoneNumberType

    centre_id: uuid.UUID = Field(foreign_key="centre.id")
    centre: Centre = Relationship(sa_relationship_kwargs={"lazy": "selectin"})

    title: str | None

    is_active: bool = Field(default=True, nullable=False, index=True)
    is_verified: bool = Field(default=False, nullable=False, index=True)

    is_superuser: bool = Field(default=False, nullable=False)

    def __repr__(self):
        return f"User: {self.username}"
