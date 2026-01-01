from apps.branch.models import Branch
from apps.db.commands import custom_select
from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.errors import ResourceNotFound
from apps.hr.models import BranchEmployees
from apps.service import BaseService
from apps.types import ExpenseCategory, InvoiceTypes

from .schemas import (
    InvoiceCreateSchema,
    InvoiceReadSchema,
    InvoiceUpdateSchema,
    SalaryCreateSchema,
    SalaryDetailSchema,
    SalaryReadSchema,
    SalaryUpdateSchema,

    ExpenseCreateSchema,
    ExpenseReadSchema,
    ExpenseUpdateSchema
)


from .models import Expense, Invoice, Salary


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
    

    @classmethod
    async def update_status_invoice(
        cls,
        invoice_id: str,
        session: SessionDependency
    ) -> InvoiceReadSchema | None:
        
        invoice = await cls.get_by_id(invoice_id, session)
        if not invoice:
            raise ResourceNotFound("Invoice")

        invoice.approved = not invoice.approved

        invoice = await cls.update(invoice_id, invoice, session)
        
        return invoice


class SalaryService(BaseService[Salary, SalaryCreateSchema, SalaryUpdateSchema]):
    model = Salary


    @classmethod
    async def create(
        cls,
        obj_in: SalaryCreateSchema,
        session: SessionDependency
    ) -> Salary:
        
        manager = 1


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
    

    @classmethod
    async def get_salaries_by_user(
        cls,
        user_id: str,
        branch_id: str,
        session: SessionDependency
    ) -> list[SalaryReadSchema]:
        
        statement = (
            custom_select(Salary, None)
            .where(Salary.employee_id == user_id)
            .where(Salary.branch_id == branch_id)
            .limit(6)
        )

        salaries = await session.exec(statement)

        return salaries.all()
         


class ExpenseService(BaseService[Expense, ExpenseCreateSchema, ExpenseUpdateSchema]):
    model = Expense

    @classmethod
    async def get_branch_expenses(
        cls,
        branch_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
        expense_type: ExpenseCategory | None = None
    ) -> list[ExpenseReadSchema] | None:
        
        statement = (
            custom_select(Expense, commons)
            .where(Expense.branch_id == branch_id)
            .where(Expense.category == expense_type if expense_type is not None else True)
        )

        expenses = await session.exec(statement)

        return expenses.all()
    
    @classmethod
    async def get_centre_expenses(
        cls,
        centre_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
        expense_type: ExpenseCategory | None = None
    ) -> list[ExpenseReadSchema] | None:
        
        statement = (
            custom_select(Expense, commons)
            .join(Branch)
            .where(Branch.centre_id == centre_id)
            .where(Expense.category == expense_type if expense_type is not None else True)
        )

        expenses = await session.exec(statement)

        return expenses.all()   


    @classmethod
    async def toggle_expense_active(
        cls,
        expense_id: str,
        session: SessionDependency
    ) -> ExpenseReadSchema | None:
        
        expense = await cls.get_by_id(expense_id, session)
        if not expense:
            raise ResourceNotFound("Expense")

        expense.active = not expense.active

        expense = await cls.update(expense_id, expense, session)
        
        return expense

