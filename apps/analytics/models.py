import uuid
from datetime import date

from sqlmodel import Field

from apps.auth.models import Membership
from apps.db.basemodel import CentreOwned, SoftDelete, Table, reference, related


class StudentContact(Table, CentreOwned, SoftDelete, table=True):
    """Somebody has spoken with a student who may leave, or with the parents."""

    __tablename__ = "student_contact"

    student_id: uuid.UUID = reference("student.id")
    note: str = Field(max_length=500, nullable=False)
    # Until this day the student is not in the list of those to call.
    quiet_until: date = Field(nullable=False)
    created_by_id: uuid.UUID | None = reference("membership.id", optional=True)

    created_by: Membership | None = related()
