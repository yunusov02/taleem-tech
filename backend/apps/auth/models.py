import uuid
from datetime import date

from sqlalchemy import ARRAY, Index, String, text
from sqlmodel import Field, Relationship, SQLModel

from apps import clock
from apps.db.basemodel import (
    CentreOwned,
    SoftDelete,
    Table,
    choice,
    reference,
    related,
)
from apps.types import RoleCode
from apps.users.models import User


class Role(Table, CentreOwned, SoftDelete, table=True):
    """A named set of permissions. The list of permissions is in permissions.py."""

    __table_args__ = (
        Index(
            "uq_role_name",
            "centre_id",
            "name",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("uq_role_code", "centre_id", "code", unique=True),
    )

    code: RoleCode | None = Field(default=None, sa_type=choice(RoleCode), nullable=True)
    name: str = Field(max_length=50, nullable=False)
    permissions: list[str] = Field(
        default_factory=list, sa_type=ARRAY(String(50)), nullable=False
    )
    # Sees only the groups they teach, with their students and lessons.
    own_groups_only: bool = Field(default=False, nullable=False)


class MembershipRole(CentreOwned, SQLModel, table=True):
    __tablename__ = "membership_role"

    membership_id: uuid.UUID = Field(foreign_key="membership.id", primary_key=True)
    role_id: uuid.UUID = Field(foreign_key="role.id", primary_key=True, index=True)


class MembershipBranch(CentreOwned, SQLModel, table=True):
    __tablename__ = "membership_branch"

    membership_id: uuid.UUID = Field(foreign_key="membership.id", primary_key=True)
    branch_id: uuid.UUID = Field(foreign_key="branch.id", primary_key=True, index=True)


class Membership(Table, CentreOwned, SoftDelete, table=True):
    """A person's job in one centre. The API calls it "staff"."""

    __table_args__ = (
        Index(
            "uq_membership_user",
            "centre_id",
            "user_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "uq_membership_extension",
            "centre_id",
            "extension",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    user_id: uuid.UUID = reference("users.id")
    is_active: bool = Field(default=True, nullable=False)
    hired_on: date = Field(default_factory=clock.today, nullable=False)
    left_on: date | None = Field(default=None)

    # If false, only the branches in membership_branch are visible.
    all_branches: bool = Field(default=True, nullable=False)

    # The telephone on their desk (apps/calls), if the centre has connected its line.
    extension: str | None = Field(default=None, max_length=5)

    user: User = related()
    roles: list[Role] = Relationship(
        link_model=MembershipRole,
        sa_relationship_kwargs={
            "lazy": "raise",
            "viewonly": True,
            "secondaryjoin": "and_(Role.id == MembershipRole.role_id, "
            "Role.deleted_at.is_(None))",
        },
    )

    @property
    def name(self) -> str:
        """Needs `user` to be loaded."""
        return str(self.user)
