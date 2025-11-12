import uuid

from sqlmodel import Field
from apps.db.basemodel import SoftDelete



class AdminUser(SoftDelete, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, nullable=False)

    first_name: str = Field(nullable=False, min_length=2, max_length=50)
    last_name: str = Field(nullable=False, min_length=2, max_length=50)

    username: str = Field(nullable=False, min_length=2, max_length=50, unique=True, index=True)
    password_hash: str

    email: str | None = Field(nullable=True, default=None)


    def __repr__(self):
        return f"{self.first_name}: {self.username}"
    


    