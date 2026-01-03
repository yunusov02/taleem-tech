import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from src.apps.branch.schemas import BranchOnlyReadSchema
from src.core.types import GenderType, PhoneNumberType, StudentType


class StudentBase(BaseModel):
    first_name: str = Field(min_length=2, max_length=100)
    last_name: str = Field(min_length=2, max_length=100)
    phone_number: PhoneNumberType
    branch_id: uuid.UUID  # UUID as string
    status: StudentType


class StudentCreateSchema(StudentBase):
    pass


class StudentUpdateSchema(StudentBase):
    pass


class StudentReadSchema(StudentBase):
    id: uuid.UUID
    sui: str
    balance: Decimal
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class StudentInfoBase(BaseModel):
    address: Optional[str] = None
    birthday: date | None = None
    gender: GenderType | None = None
    guardian_name: str | None = None
    guardian_phone: PhoneNumberType | None = None
    notes: str | None = None
    left_reason: str | None = None
    left_text: str | None = None


class StudentInfoCreateSchema(StudentInfoBase):
    student_id: uuid.UUID


class StudentInfoUpdateSchema(StudentInfoBase):
    pass


class StudentInfoReadSchema(StudentInfoBase):
    id: uuid.UUID
    student_id: uuid.UUID


class StudentDetailSchema(StudentReadSchema):
    branch_id: uuid.UUID | None = Field(default=None, exclude=True)
    branch: BranchOnlyReadSchema
    info: StudentInfoReadSchema | None = None

    model_config = ConfigDict(from_attributes=True)
