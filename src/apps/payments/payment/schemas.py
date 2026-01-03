import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from src.apps.branch.schemas import BranchOnlyReadSchema
from src.apps.student.schemas import StudentReadSchema
from src.apps.users.schemas import UserReadOnlySchema
from src.core.types import PaymentStatus, PaymentTypes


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
