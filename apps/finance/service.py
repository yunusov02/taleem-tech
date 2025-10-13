from apps.service import BaseService
from .schemas import (
    InvoiceCreateSchema,
    InvoiceReadSchema,
    InvoiceUpdateSchema,

    SalaryCreateSchema,
    SalaryReadSchema,
    SalaryUpdateSchema
)


from .models import Invoice, Salary


class InvoiceService(BaseService[Invoice, InvoiceCreateSchema, InvoiceUpdateSchema]):
    model = Invoice



class SalaryService(BaseService[Salary, SalaryCreateSchema, SalaryUpdateSchema]):
    model = Salary


