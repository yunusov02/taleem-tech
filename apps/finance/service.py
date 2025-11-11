from sqlmodel import select
from apps.branch.models import Branch
from apps.db.commands import custom_select
from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.hr.models import BranchEmployees
from apps.service import BaseService
from apps.types import InvoiceTypes
from .schemas import (
    InvoiceCreateSchema,
    InvoiceReadSchema,
    InvoiceUpdateSchema,
    SalaryCreateSchema,
    SalaryDetailSchema,
    SalaryReadSchema,
    SalaryUpdateSchema,
)


from .models import Invoice, Salary


class InvoiceService(BaseService[Invoice, InvoiceCreateSchema, InvoiceUpdateSchema]):
    model = Invoice

    @classmethod
    async def get_branch_invoices(
        cls,
        branch_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
        invoice_type: InvoiceTypes | None = None
    ) -> list[InvoiceReadSchema] | None:
        
        statement = custom_select(
            Invoice, 
            commons, 
            Invoice.branch_id == branch_id, 
            Invoice.type == invoice_type if invoice_type is not None else True
        )

        invoices = await session.exec(statement)

        return invoices.all()
    

    @classmethod
    async def get_centre_invocies(
        cls,
        centre_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
        invoice_type: InvoiceTypes | None = None
    ) -> list[InvoiceReadSchema] | None:
        
        statement = (
            custom_select(Invoice, commons)
            .join(Branch)
            .where(Branch.centre_id == centre_id)
            .where(Invoice.type == invoice_type if invoice_type is not None else True)
        )

        invoices = await session.exec(statement)

        return invoices.all()


class SalaryService(BaseService[Salary, SalaryCreateSchema, SalaryUpdateSchema]):
    model = Salary


    @classmethod
    async def get_salaries_by_branch_employee(
        cls,
        branch_employee_id: str,
        session: SessionDependency
    ) -> list[SalaryDetailSchema]:
        
        statement = (
            custom_select(Salary, None)
            .join(BranchEmployees, BranchEmployees.employee_id == Salary.employee_id)
            .where(BranchEmployees.id == branch_employee_id)
        )

        salaries = await session.exec(statement)

        return salaries.all()






