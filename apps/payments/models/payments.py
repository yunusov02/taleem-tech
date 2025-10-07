import uuid
from decimal import Decimal

from sqlmodel import Field
from apps.db.basemodel import SoftDelete
from apps.types import PaymentTypes

class Payment(SoftDelete, table=True):
    
    id: uuid.UUID
    student_id: uuid.UUID
    amount: Decimal = Field(default=0)
    type: str = Field(default=PaymentTypes.CASH, nullable=False)
    author_id: uuid.UUID
    branch_id: uuid.UUID


#  Add balance field in Student model

