import uuid
from datetime import date, datetime
from typing import Any

from pydantic import Field

from apps.schemas import Input, Money, Output, Reference, partial
from apps.types import Gender, GuardianRelation, PhoneNumber, StudentStatus


class GuardianInput(Input):
    """A phone number that is already known brings back the same person."""

    full_name: str = Field(min_length=2, max_length=200)
    phone_number: PhoneNumber
    relation: GuardianRelation = GuardianRelation.OTHER
    is_primary: bool = False


GuardianUpdate = partial("GuardianUpdate", GuardianInput)


class GuardianRead(Output):
    id: uuid.UUID
    full_name: str
    phone_number: str
    relation: GuardianRelation
    is_primary: bool


class StudentInput(Input):
    first_name: str = Field(min_length=2, max_length=100)
    last_name: str = Field(min_length=2, max_length=100)
    phone_number: PhoneNumber | None = None
    branch_id: uuid.UUID
    status: StudentStatus = StudentStatus.ACTIVE
    birthday: date | None = None
    gender: Gender | None = None
    address: str | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    notes: str | None = None
    referred_by_id: uuid.UUID | None = None  # the student who has brought them
    custom_values: dict[str, Any] = {}

    guardians: list[GuardianInput] = []


StudentUpdate = partial("StudentUpdate", StudentInput, exclude={"guardians"})


class StudentRead(Output):
    id: uuid.UUID
    code: str
    first_name: str
    last_name: str
    phone_number: str | None
    status: StudentStatus
    branch: Reference
    created_at: datetime
    # Empty for those who may not see payments.
    balance: Money | None = None


class StudentDetail(StudentRead):
    birthday: date | None
    gender: Gender | None
    address: str | None
    latitude: float | None
    longitude: float | None
    notes: str | None
    custom_values: dict[str, Any]
    guardians: list[GuardianRead] = []
    referred_by: Reference | None = None
    has_brought: list[Reference] = []
