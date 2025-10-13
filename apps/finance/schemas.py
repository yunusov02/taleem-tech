import uuid
from pydantic import BaseModel, Field

from apps.types import InvoiceCategory, InvoiceTypes


class InvoiceBaseSchema(BaseModel):
    manager_id: uuid.UUID
    approved: bool = False
    amount: int = 0
    type: InvoiceTypes
    category: InvoiceCategory
    description: str


class InvoiceCreateSchema(InvoiceBaseSchema):
    pass


class InvoiceReadSchema(InvoiceBaseSchema):
    id: uuid.UUID
    branch_id: uuid.UUID


class InvoiceUpdateSchema(InvoiceBaseSchema):
    pass


class SalaryBaseSchema(BaseModel):
    employee_id: uuid.UUID
    manager_id: uuid.UUID

    appr_emp: bool = False
    appr_man: bool = False
    amount: int


class  SalaryCreateSchema(SalaryBaseSchema):
    pass


class SalaryReadSchema(SalaryBaseSchema):
    id: uuid.UUID
    branch_id: uuid.UUID

    pass


class SalaryUpdateSchema(SalaryBaseSchema):

    pass

