import uuid
from decimal import Decimal

from sqlmodel import Field, Relationship

from src.apps.branch.models import Branch
from src.apps.student.models import Student
from src.apps.users.models import Users
from src.core.types import PaymentStatus, PaymentTypes
from src.db.basemodel import SoftDelete


class Payment(SoftDelete, table=True):

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    amount: Decimal = Field(default=0)
    type: str = Field(default=PaymentTypes.CASH, nullable=False)
    status: str = Field(default=PaymentStatus.APPROVED, nullable=False)

    student_id: uuid.UUID = Field(foreign_key="student.id")
    author_id: uuid.UUID = Field(foreign_key="users.id")
    branch_id: uuid.UUID = Field(foreign_key="branch.id")

    student: Student = Relationship(sa_relationship_kwargs={"lazy": "selectin"})
    author: Users = Relationship(sa_relationship_kwargs={"lazy": "selectin"})
    branch: Branch = Relationship(sa_relationship_kwargs={"lazy": "selectin"})
