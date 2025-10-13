from fastapi import APIRouter, HTTPException, status

from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.errors import ResourceNotFound

from .service import SalaryService, InvoiceService

from .schemas import (
    InvoiceCreateSchema, 
    InvoiceReadSchema,
    InvoiceUpdateSchema,

    SalaryCreateSchema,
    SalaryReadSchema,
    SalaryUpdateSchema
)

from .models import Salary, Invoice



invoices = APIRouter()
salaries = APIRouter()


@invoices.get("/", response_model=list[InvoiceReadSchema])
async def get_all_invoices(
    session: SessionDependency,
    common: CommonParametersDependency
) -> list[InvoiceReadSchema] | None:
    
    all_invoices = await InvoiceService.get_all(session, common)

    return all_invoices


@invoices.get('/{invoice_id}', response_model=InvoiceReadSchema)
async def get_invoice_by_id(
    invoice_id: str,
    session: SessionDependency,
    common: CommonParametersDependency
) -> InvoiceReadSchema | None:
    
    invoice = await InvoiceService.get_by_id(invoice_id, session, common)

    if invoice is None:
        raise ResourceNotFound("Invoice")


@invoices.post("/", response_model=InvoiceReadSchema, status_code=status.HTTP_201_CREATED)
async def create_invoice(invoice_data: InvoiceCreateSchema, session: SessionDependency) -> InvoiceReadSchema:

    invoice_to_create = await InvoiceService.create(invoice_data, session)

    if invoice_to_create is None:
        raise ResourceNotFound("Invoice")

    return invoice_to_create


@invoices.put("/{invoice_id}", response_model=InvoiceReadSchema, status_code=status.HTTP_201_CREATED)
async def update_invoice(
    invoice_id: str,
    invoice_data: InvoiceUpdateSchema,
    session: SessionDependency
) -> InvoiceReadSchema | None:
    
    invoice_to_update = await InvoiceService.update(invoice_id, invoice_data, session)

    if invoice_to_update is None:
        raise ResourceNotFound("Invoice")



@invoices.delete("/{invoice_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_invoice(
    invoice_id: str,
    session: SessionDependency
) -> None:
    
    invoice_to_delete = await InvoiceService.delete(invoice_id, session)

    if invoice_to_delete:
        raise ResourceNotFound("Invoice")


# ==============================================================================
# Salary
# ==============================================================================

@salaries.get('/', response_model=list[SalaryReadSchema])
async def get_all_salaries(
    session: SessionDependency, 
    common: CommonParametersDependency
) -> list[SalaryReadSchema] | None:

    all_salaries = await SalaryService.get_all(session, common)

    return all_salaries


@salaries.get('/{salary_id}', response_model=SalaryReadSchema)
async def get_salary_by_id(
    salary_id: str,
    session: SessionDependency,
    common: CommonParametersDependency
) -> SalaryReadSchema | None:

    salary = await SalaryService.get_by_id(salary_id, session)

    if salary is None:
        raise ResourceNotFound("Salary")
    

@salaries.post('/', response_model=SalaryReadSchema, status_code=status.HTTP_201_CREATED)
async def create_salary(
    salary_data: SalaryCreateSchema, 
    session: SessionDependency
) -> SalaryReadSchema | None:
    
    salary = await SalaryService.create(salary_data, session)

    if salary is None:
        raise ResourceNotFound("Salary")
    
    return salary
    

@salaries.put('/{salary_id}', response_model=SalaryReadSchema, status_code=status.HTTP_200_OK)
async def update_salary(
    salary_id: str,
    salary_data: SalaryUpdateSchema,
    session: SessionDependency
) -> SalaryReadSchema | None:
    
    salary = await SalaryService.update(salary_id, salary_data, session)

    if salary is None:
        raise ResourceNotFound("Salary")
    
    return salary
    

@salaries.delete('/{salary_id}', status_code=status.HTTP_204_NO_CONTENT)
async def delete_salary(salary_id: str, session: SessionDependency):

    salary = await SalaryService.delete(salary_id, session)

    if salary:
        raise ResourceNotFound("Salary")