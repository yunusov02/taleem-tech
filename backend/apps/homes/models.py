import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint
from sqlmodel import Field

from apps import clock
from apps.auth.models import Membership
from apps.db.basemodel import (
    TIMESTAMP,
    CentreOwned,
    Table,
    choice,
    reference,
    related,
)
from apps.student.models import Student
from apps.types import AgreedAs


class StudentHome(Table, CentreOwned, table=True):
    """Where a student lives, as a point on the map. It is not where they are now.

    There is a point only as long as somebody agrees to it. When they change their
    mind it is erased, and what stays is who had agreed and when.
    """

    __tablename__ = "student_home"
    __table_args__ = (
        CheckConstraint(
            "(latitude IS NULL) = (withdrawn_at IS NOT NULL) "
            "AND (longitude IS NULL) = (withdrawn_at IS NOT NULL)",
            name="agreed",
        ),
        CheckConstraint("latitude BETWEEN -90 AND 90", name="latitude"),
        CheckConstraint("longitude BETWEEN -180 AND 180", name="longitude"),
    )

    student_id: uuid.UUID = reference("student.id", unique=True)
    latitude: float | None = Field(default=None)
    longitude: float | None = Field(default=None)
    agreed_by: str = Field(max_length=200, nullable=False)  # the name
    agreed_as: AgreedAs = Field(sa_type=choice(AgreedAs), nullable=False)
    agreed_at: datetime = Field(
        default_factory=clock.now, sa_type=TIMESTAMP, nullable=False
    )
    # Who has written it down. Empty: they have sent it themselves from Telegram.
    created_by_id: uuid.UUID | None = reference("membership.id", optional=True)
    withdrawn_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)

    student: Student = related()
    created_by: Membership | None = related()
