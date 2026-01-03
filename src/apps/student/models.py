import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlmodel import Field, Relationship, SQLModel

from src.apps.branch.models import Branch
from src.core.types import GenderType, PhoneNumberType, StudentType
from src.db.basemodel import SoftDelete

from .utils import student_unique_identifier_factory


class Student(SoftDelete, table=True):

    # add field to generate UNIQUE Student Identifier
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    sui: str = Field(
        default_factory=student_unique_identifier_factory, unique=True, nullable=False
    )

    first_name: str = Field(min_length=2, max_length=100, nullable=False, index=True)
    last_name: str = Field(min_length=2, max_length=100, nullable=False, index=True)
    phone_number: PhoneNumberType

    balance: Decimal = Field(default=0)

    branch_id: uuid.UUID = Field(foreign_key="branch.id", nullable=False)
    branch: Branch = Relationship(sa_relationship_kwargs={"lazy": "selectin"})

    status: str = Field(default=StudentType.ACTIVE, nullable=False, index=True)

    info: "StudentInfo" = Relationship(
        back_populates="student", sa_relationship_kwargs={"lazy": "selectin"}
    )

    def __repr__(self) -> str:
        return f"<Student {self.first_name} {self.last_name}>"


class StudentInfo(SoftDelete, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)

    student_id: uuid.UUID = Field(foreign_key="student.id", nullable=False)
    student: Student = Relationship(back_populates="info")

    # address
    address: str | None = None
    longitude: float | None = None
    latitude: float | None = None

    # Additional info
    birthday: date | None = None
    gender: str | None = None
    guardian_name: str | None = None
    guardian_phone: PhoneNumberType | None = None
    notes: str | None = None

    left_reason: str | None = None
    left_text: str | None = None

    def __repr__(self) -> str:
        return f"<StudentInfo {self.student_id}>"
