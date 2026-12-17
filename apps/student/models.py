import secrets
import string
import uuid
from datetime import date
from typing import Any

from sqlalchemy import Index, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from apps.branch.models import Branch
from apps.db.basemodel import (
    CentreOwned,
    SoftDelete,
    Table,
    choice,
    reference,
    related,
)
from apps.types import Gender, GuardianRelation, StudentStatus


def new_student_code() -> str:
    letters = "".join(secrets.choice(string.ascii_uppercase) for _ in range(3))
    return f"{letters}{secrets.randbelow(10**6):06}"


class Student(Table, CentreOwned, SoftDelete, table=True):
    """The balance is not stored here: it is the sum of ledger_entry."""

    __table_args__ = (
        Index("uq_student_code", "centre_id", "code", unique=True),
        Index("ix_student_list", "centre_id", "created_at"),
        Index("ix_student_phone", "centre_id", "phone_number"),
    )

    code: str = Field(default_factory=new_student_code, max_length=20, nullable=False)
    first_name: str = Field(max_length=100, nullable=False)
    last_name: str = Field(max_length=100, nullable=False)
    # Often a child without a phone: then the guardians' numbers are used.
    phone_number: str | None = Field(default=None, max_length=20)

    branch_id: uuid.UUID = reference("branch.id")
    status: StudentStatus = Field(
        default=StudentStatus.ACTIVE, sa_type=choice(StudentStatus), nullable=False
    )

    birthday: date | None = Field(default=None)
    gender: Gender | None = Field(default=None, sa_type=choice(Gender))
    address: str | None = Field(default=None)
    latitude: float | None = Field(default=None)
    longitude: float | None = Field(default=None)
    notes: str | None = Field(default=None)
    # Who has brought this student (apps/payments/referral.py).
    referred_by_id: uuid.UUID | None = reference("student.id", optional=True)

    custom_values: dict[str, Any] = Field(
        default_factory=dict, sa_type=JSONB, nullable=False
    )

    branch: Branch = related()

    @property
    def name(self) -> str:
        return f"{self.first_name} {self.last_name}"


class Guardian(Table, CentreOwned, SoftDelete, table=True):
    """A parent. Two students with the same guardian are siblings."""

    __table_args__ = (
        Index(
            "uq_guardian_phone",
            "centre_id",
            "phone_number",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    full_name: str = Field(max_length=200, nullable=False)
    phone_number: str = Field(max_length=20, nullable=False)


class StudentGuardian(CentreOwned, SQLModel, table=True):
    __tablename__ = "student_guardian"

    student_id: uuid.UUID = Field(foreign_key="student.id", primary_key=True)
    guardian_id: uuid.UUID = Field(
        foreign_key="guardian.id", primary_key=True, index=True
    )
    relation: GuardianRelation = Field(
        default=GuardianRelation.OTHER, sa_type=choice(GuardianRelation), nullable=False
    )
    is_primary: bool = Field(default=False, nullable=False)

    guardian: Guardian = related()
