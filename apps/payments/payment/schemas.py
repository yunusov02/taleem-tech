from datetime import datetime
from decimal import Decimal
import uuid

from pydantic import BaseModel, ConfigDict

from apps.branch.schemas import BranchOnlyReadSchema
from apps.student.schemas import StudentReadSchema
from apps.types import PaymentStatus, PaymentTypes
from apps.users.schemas import UserReadOnlySchema


class PaymentBaseSchema(BaseModel):
    amount: Decimal
    type: PaymentTypes
    status: PaymentStatus



class PaymentCreateSchema(PaymentBaseSchema):
    student_id: uuid.UUID
    author_id: uuid.UUID
    branch_id: uuid.UUID


class PaymentUpdateSchema(PaymentBaseSchema):
    author_id: uuid.UUID


class PaymentReadSchema(BaseModel):
    id: uuid.UUID
    amount: Decimal
    type: PaymentTypes
    status: PaymentStatus
    student: StudentReadSchema
    author: UserReadOnlySchema
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
