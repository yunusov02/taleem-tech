import uuid
from decimal import Decimal

from sqlmodel import Field, Relationship
from apps.branch.models import Branch
from apps.db.basemodel import SoftDelete
from apps.types import PaymentStatus, PaymentTypes
from apps.users.models import Users

class Payment(SoftDelete, table=True):
    
    id: uuid.UUID
    student_id: uuid.UUID
    amount: Decimal = Field(default=0)
    type: str = Field(default=PaymentTypes.CASH, nullable=False)
    status: str = Field(default=PaymentStatus.APPROVED, nullable=False)
    
    author_id: uuid.UUID
    branch_id: uuid.UUID
    
    author: Users = Relationship(sa_relationship_kwargs={"lazy": "selectin"})
    branch: Branch = Relationship(sa_relationship_kwargs={"lazy": "selectin"})


