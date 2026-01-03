import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from src.apps.branch.schemas import BranchOnlyReadSchema
from src.apps.users.schemas import UserReadOnlySchema
from src.core.types import ExpenseCategory, ExpenseFrequency, InvoiceTypes


class InvoiceBaseSchema(BaseModel):
    manager_id: uuid.UUID
    author_id: uuid.UUID
    approved: bool = (
        True  # for now, only manager can create invoice, so approved by default
    )
    amount: int = 0
    type: InvoiceTypes
    description: str


class InvoiceCreateSchema(InvoiceBaseSchema):
    branch_id: uuid.UUID


class InvoiceReadSchema(InvoiceBaseSchema):
    id: uuid.UUID
    created_at: datetime


class InvoiceUpdateSchema(InvoiceBaseSchema):
    pass


class SalaryBaseSchema(BaseModel):
    employee_id: uuid.UUID
    manager_id: uuid.UUID

    appr_emp: bool = False
    appr_man: bool = False
    amount: int
    bonus: Optional[int] = 0

    branch_id: uuid.UUID


class SalaryCreateSchema(SalaryBaseSchema):
    pass


class SalaryReadSchema(BaseModel):
    id: uuid.UUID
    employee: UserReadOnlySchema
    manager: UserReadOnlySchema
    branch: BranchOnlyReadSchema

    appr_emp: bool = False
    appr_man: bool = False
    amount: int
    bonus: int

    created_at: datetime

    pass


class SalaryUpdateSchema(SalaryBaseSchema):

    appr_emp: bool = False
    appr_man: bool = False
    amount: int
    bonus: Optional[int] = 0


class SalaryDetailSchema(BaseModel):
    id: uuid.UUID
    employee: UserReadOnlySchema
    manager: UserReadOnlySchema
    branch: BranchOnlyReadSchema

    appr_emp: bool = False
    appr_man: bool = False

    amount: int
    bonus: int

    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ExpenseBaseSchema(BaseModel):
    name: str
    amount: int
    frequency: ExpenseFrequency
    category: ExpenseCategory
    description: str | None = None
    active: bool = True


class ExpenseCreateSchema(ExpenseBaseSchema):
    branch_id: uuid.UUID


class ExpenseReadSchema(ExpenseBaseSchema):
    id: uuid.UUID
    branch_id: uuid.UUID
    created_at: datetime


class ExpenseUpdateSchema(ExpenseBaseSchema):
    pass
