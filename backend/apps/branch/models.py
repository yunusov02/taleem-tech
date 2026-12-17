import uuid

from sqlalchemy import CheckConstraint, Index, text
from sqlmodel import Field

from apps.auth.models import Membership
from apps.db.basemodel import CentreOwned, SoftDelete, Table, reference, related


class Branch(Table, CentreOwned, SoftDelete, table=True):
    __table_args__ = (
        Index(
            "uq_branch_name",
            "centre_id",
            "name",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        CheckConstraint("(latitude IS NULL) = (longitude IS NULL)", name="place"),
    )

    name: str = Field(max_length=50, nullable=False)
    location: str | None = Field(default=None)
    latitude: float | None = Field(default=None)
    longitude: float | None = Field(default=None)
    manager_id: uuid.UUID | None = reference("membership.id", optional=True)

    manager: Membership | None = related()
