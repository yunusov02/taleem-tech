from datetime import datetime
from decimal import Decimal
import uuid

from pydantic import BaseModel, ConfigDict

from apps.branch.schemas import BranchOnlyReadSchema
from apps.student.schemas import StudentReadSchema
from apps.types import PaymentStatus, PaymentTypes
from apps.users.schemas import UserReadOnlySchema


class PaymentBaseSchema(BaseModel):
    """No status here: it only changes by cancelling the payment."""

    amount: Decimal
    type: PaymentTypes
    author_id: uuid.UUID | None = None  # set by the server to the current user


class PaymentCreateSchema(PaymentBaseSchema):
    student_id: uuid.UUID
    branch_id: uuid.UUID


class PaymentUpdateSchema(PaymentBaseSchema):
    pass


class PaymentReadSchema(BaseModel):
    id: uuid.UUID
    amount: Decimal
    type: PaymentTypes
    status: PaymentStatus
    student: StudentReadSchema
    author: UserReadOnlySchema
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
