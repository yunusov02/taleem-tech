import uuid

from sqlalchemy import CheckConstraint, Index, text
from sqlmodel import Field

from apps.branch.models import Branch
from apps.db.basemodel import CentreOwned, SoftDelete, Table, reference, related


class Room(Table, CentreOwned, SoftDelete, table=True):
    __table_args__ = (
        Index(
            "uq_room_name",
            "branch_id",
            "name",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        CheckConstraint("capacity > 0", name="capacity"),
    )

    name: str = Field(max_length=50, nullable=False)
    capacity: int | None = Field(default=None)
    branch_id: uuid.UUID = reference("branch.id")

    branch: Branch = related()
