import uuid
from datetime import date

from sqlalchemy import Index, text
from sqlmodel import Field

from apps import clock
from apps.auth.models import Membership
from apps.db.basemodel import CentreOwned, SoftDelete, Table, reference, related
from apps.student.models import Student


class ContractTemplate(Table, CentreOwned, SoftDelete, table=True):
    """What a centre has written instead of the usual text (contract.py)."""

    __tablename__ = "contract_template"
    __table_args__ = (
        Index(
            "uq_contract_template_centre",
            "centre_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    text: str = Field(nullable=False)


class Contract(Table, CentreOwned, SoftDelete, table=True):
    """The text is kept as it was signed, whatever happens to the template later."""

    __table_args__ = (Index("uq_contract_number", "centre_id", "number", unique=True),)

    number: int = Field(nullable=False)
    student_id: uuid.UUID = reference("student.id")
    enrollment_id: uuid.UUID = reference("enrollment.id")
    signed_on: date = Field(default_factory=clock.today, nullable=False)
    text: str = Field(nullable=False)
    created_by_id: uuid.UUID | None = reference("membership.id", optional=True)

    student: Student = related()
    created_by: Membership | None = related()
