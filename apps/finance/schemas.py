from datetime import datetime
import uuid
from pydantic import BaseModel, ConfigDict, Field

from apps.types import ExpenseCategory, ExpenseFrequency, InvoiceTypes
from apps.users.schemas import UserReadOnlySchema


class InvoiceBaseSchema(BaseModel):
    manager_id: uuid.UUID
    approved: bool = False
    amount: int = 0
    type: InvoiceTypes
    description: str
    



class InvoiceCreateSchema(InvoiceBaseSchema):
    branch_id: uuid.UUID


class InvoiceReadSchema(InvoiceBaseSchema):
    id: uuid.UUID


class InvoiceUpdateSchema(InvoiceBaseSchema):
    pass


class SalaryBaseSchema(BaseModel):
    employee_id: uuid.UUID
    manager_id: uuid.UUID

    appr_emp: bool = False
    appr_man: bool = False
    amount: int


class SalaryCreateSchema(SalaryBaseSchema):
    pass


class SalaryReadSchema(SalaryBaseSchema):
    id: uuid.UUID
    branch_id: uuid.UUID

    pass


class SalaryUpdateSchema(SalaryBaseSchema):

    pass


class SalaryDetailSchema(BaseModel):
    id: uuid.UUID
    employee: UserReadOnlySchema
    manager: UserReadOnlySchema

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
    pass

class ExpenseReadSchema(ExpenseBaseSchema):
    id: uuid.UUID

class ExpenseUpdateSchema(ExpenseBaseSchema):
    pass

