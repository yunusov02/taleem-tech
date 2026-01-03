import uuid
from datetime import datetime

from sqlmodel import Field, Relationship

from src.apps.branch.models import Branch
from src.apps.users.models import Users
from src.core.types import ExpenseCategory, ExpenseFrequency, InvoiceTypes
from src.db.basemodel import SoftDelete


class Invoice(SoftDelete, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)

    manager_id: uuid.UUID = Field(foreign_key="users.id")
    manager: Users = Relationship(
        sa_relationship_kwargs={
            "lazy": "selectin",
            "foreign_keys": "Invoice.manager_id",
        }
    )

    approved: bool = False
    amount: int = 0
    type: str = Field(default=InvoiceTypes.INCOME, nullable=False)
    description: str

    branch_id: uuid.UUID = Field(foreign_key="branch.id")
    branch: Branch = Relationship(sa_relationship_kwargs={"lazy": "selectin"})

    author_id: uuid.UUID = Field(foreign_key="users.id")
    author: Users = Relationship(
        sa_relationship_kwargs={"lazy": "selectin", "foreign_keys": "Invoice.author_id"}
    )


class Expense(SoftDelete, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)

    name: str
    amount: int = Field(default=0)
    frequency: str = Field(default=ExpenseFrequency.MONTHLY, nullable=False)
    category: str = Field(default=ExpenseCategory.OTHER, nullable=False)
    description: str | None = None
    active: bool = True

    branch_id: uuid.UUID = Field(foreign_key="branch.id")
    branch: Branch = Relationship(sa_relationship_kwargs={"lazy": "selectin"})


class Salary(SoftDelete, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)

    employee_id: uuid.UUID = Field(foreign_key="users.id")
    employee: Users = Relationship(
        sa_relationship_kwargs={
            "lazy": "selectin",
            "foreign_keys": "Salary.employee_id",
        }
    )

    appr_emp: bool = False  # approved by employee
    appr_man: bool = False  # approved by manager

    amount: int = 0
    bonus: int = 0

    manager_id: uuid.UUID = Field(foreign_key="users.id")
    manager: Users = Relationship(
        sa_relationship_kwargs={"lazy": "selectin", "foreign_keys": "Salary.manager_id"}
    )

    branch_id: uuid.UUID = Field(foreign_key="branch.id")
    branch: Branch = Relationship(sa_relationship_kwargs={"lazy": "selectin"})
