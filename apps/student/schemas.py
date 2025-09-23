import uuid
from datetime import datetime
from pydantic import BaseModel, Field
from typing import Optional
from apps.types import PhoneNumberType, StudentType, GenderType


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


class StudentInfoBase(BaseModel):
    address: Optional[str] = None
    birthday: datetime | None = None
    gender: GenderType | None = None
    guardian_name: str | None = None
    guardian_phone: PhoneNumberType | None = None
    notes: str | None = None
    

class StudentInfoCreateSchema(StudentInfoBase):
    student_id: uuid.UUID
    


class StudentInfoUpdateSchema(StudentInfoBase):
    pass


class StudentInfoReadSchema(StudentInfoBase):
    id: uuid.UUID
    student_id: uuid.UUID

