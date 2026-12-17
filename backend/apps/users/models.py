from datetime import datetime

from sqlmodel import Field

from apps.db.basemodel import TIMESTAMP, SoftDelete, Table


class User(Table, SoftDelete, table=True):
    """A person who can log in. What they may do depends on their memberships."""

    __tablename__ = "users"

    first_name: str = Field(max_length=50, nullable=False)
    last_name: str = Field(max_length=50, nullable=False)
    phone_number: str = Field(max_length=20, nullable=False, unique=True)
    username: str | None = Field(default=None, max_length=50, unique=True)
    email: str | None = Field(default=None, max_length=254)

    # Empty for people who only log in with a code from Telegram.
    password_hash: str | None = Field(default=None)
    # A new password ends every session that was opened with the old one.
    password_changed_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)
    qtest_user_id: str | None = Field(default=None, max_length=64, unique=True)

    is_active: bool = Field(default=True, nullable=False)
    last_login_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)

    def __str__(self) -> str:
        return f"{self.first_name} {self.last_name}"
