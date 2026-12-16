from fastapi import APIRouter, status

from apps.auth.dependencies import ACCOUNTING, PAYROLL, PAYROLL_READERS
from apps.auth.tenancy import (
    OwnedExpense,
    OwnedInvoice,
    OwnedSalary,
    TenantDependency,
)
from apps.branch.models import Branch
from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.users.models import Users

from .models import Expense, Invoice, Salary
from .schemas import (
    ExpenseCreateSchema,
    ExpenseReadSchema,
    ExpenseUpdateSchema,
    InvoiceCreateSchema,
    InvoiceReadSchema,
    InvoiceUpdateSchema,
    SalaryCreateSchema,
    SalaryReadSchema,
    SalaryUpdateSchema,
)
from .service import ExpenseService, InvoiceService, SalaryService

invoices = APIRouter()
salaries = APIRouter()
expenses = APIRouter()


@invoices.get("/", response_model=list[InvoiceReadSchema], dependencies=[ACCOUNTING])
async def get_all_invoices(
    session: SessionDependency,
    commons: CommonParametersDependency,
    tenant: TenantDependency,
):
    return await InvoiceService.get_all(session, commons, tenant.owns(Invoice))


@invoices.get(
    "/{invoice_id}", response_model=InvoiceReadSchema, dependencies=[ACCOUNTING]
)
async def get_invoice_by_id(invoice: OwnedInvoice):
    return invoice


@invoices.post(
    "/",
    response_model=InvoiceReadSchema,
    status_code=status.HTTP_201_CREATED,
    dependencies=[ACCOUNTING],
)
async def create_invoice(
    invoice_data: InvoiceCreateSchema,
    session: SessionDependency,
    tenant: TenantDependency,
):
    await tenant.check(
        (Branch, invoice_data.branch_id), (Users, invoice_data.manager_id)
    )
    invoice_data.author_id = tenant.user.id
    return await InvoiceService.create(invoice_data, session)


@invoices.put(
    "/{invoice_id}", response_model=InvoiceReadSchema, dependencies=[ACCOUNTING]
)
async def update_invoice(
    invoice: OwnedInvoice,
    invoice_data: InvoiceUpdateSchema,
    session: SessionDependency,
    tenant: TenantDependency,
):
    await tenant.check((Users, invoice_data.manager_id))
    invoice_data.author_id = invoice.author_id
    return await InvoiceService.update(invoice.id, invoice_data, session)


@invoices.delete(
    "/{invoice_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[ACCOUNTING]
)
async def delete_invoice(invoice: OwnedInvoice, session: SessionDependency) -> None:
    await InvoiceService.delete(invoice.id, session)


# ==============================================================================
# Salary
# ==============================================================================


@salaries.get(
    "/", response_model=list[SalaryReadSchema], dependencies=[PAYROLL_READERS]
)
async def get_all_salaries(
    session: SessionDependency,
    commons: CommonParametersDependency,
    tenant: TenantDependency,
):
    return await SalaryService.get_all(session, commons, tenant.owns(Salary))


@salaries.get(
    "/{salary_id}", response_model=SalaryReadSchema, dependencies=[PAYROLL_READERS]
)
async def get_salary_by_id(salary: OwnedSalary):
    return salary


@salaries.post(
    "/",
    response_model=SalaryReadSchema,
    status_code=status.HTTP_201_CREATED,
    dependencies=[PAYROLL],
)
async def create_salary(
    salary_data: SalaryCreateSchema,
    session: SessionDependency,
    tenant: TenantDependency,
):
    await tenant.check(
        (Branch, salary_data.branch_id),
        (Users, salary_data.employee_id),
        (Users, salary_data.manager_id),
    )
    return await SalaryService.create(salary_data, session)


@salaries.put("/{salary_id}", response_model=SalaryReadSchema, dependencies=[PAYROLL])
async def update_salary(
    salary: OwnedSalary,
    salary_data: SalaryUpdateSchema,
    session: SessionDependency,
    tenant: TenantDependency,
):
    await tenant.check(
        (Users, salary_data.employee_id), (Users, salary_data.manager_id)
    )
    return await SalaryService.update(salary.id, salary_data, session)


@salaries.delete(
    "/{salary_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[PAYROLL]
)
async def delete_salary(salary: OwnedSalary, session: SessionDependency) -> None:
    await SalaryService.delete(salary.id, session)


# ==============================================================================
# Expense
# ==============================================================================


@expenses.get("/", response_model=list[ExpenseReadSchema], dependencies=[ACCOUNTING])
async def get_all_expenses(
    session: SessionDependency,
    commons: CommonParametersDependency,
    tenant: TenantDependency,
):
    return await ExpenseService.get_all(session, commons, tenant.owns(Expense))


@expenses.get(
    "/{expense_id}", response_model=ExpenseReadSchema, dependencies=[ACCOUNTING]
)
async def get_expense_by_id(expense: OwnedExpense):
    return expense


@expenses.post(
    "/",
    response_model=ExpenseReadSchema,
    status_code=status.HTTP_201_CREATED,
    dependencies=[ACCOUNTING],
)
async def create_expense(
    expense_data: ExpenseCreateSchema,
    session: SessionDependency,
    tenant: TenantDependency,
):
    await tenant.check((Branch, expense_data.branch_id))
    return await ExpenseService.create(expense_data, session)


@expenses.put(
    "/{expense_id}", response_model=ExpenseReadSchema, dependencies=[ACCOUNTING]
)
async def update_expense(
    expense: OwnedExpense, expense_data: ExpenseUpdateSchema, session: SessionDependency
):
    return await ExpenseService.update(expense.id, expense_data, session)


@expenses.delete(
    "/{expense_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[ACCOUNTING]
)
async def delete_expense(expense: OwnedExpense, session: SessionDependency) -> None:
    await ExpenseService.delete(expense.id, session)
