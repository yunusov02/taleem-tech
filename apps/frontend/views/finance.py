from typing import Optional
from fastapi import APIRouter, Depends, Request, status, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response


from apps.finance.schemas import InvoiceCreateSchema
from apps.frontend.utils import get_flashed_messages, set_flash_message
from apps.types import InvoiceTypes
from apps.auth.utils import get_current_user_jinja
from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.errors import ResourceNotFound
from apps.finance.service import InvoiceService, SalaryService, ExpenseService
from apps.frontend.config import templates
from apps.frontend.forms.finance import InvoiceForm


finance_router = APIRouter()

@finance_router.get("/invoices/", response_class=HTMLResponse, name="finance:get-invoices")
async def get_invoices_view(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    type: Optional[InvoiceTypes] = None,
    user: dict = Depends(get_current_user_jinja),
):

    if user.get('branch_id'):
        invoices = await InvoiceService.get_branch_invoices(
            branch_id=user['branch_id'],
            session=session,
            commons=commons,
            invoice_type=type
        )
    else:
        invoices = await InvoiceService.get_centre_invocies(
            centre_id=user['centre_id'],
            session=session,
            commons=commons,
            invoice_type=type
        )    


    form = InvoiceForm()

    return templates.TemplateResponse(
        request=request,
        name="finance/invoices.html",
        context={
            "request": request,
            "user": user,
            "invoices": invoices,
            "invoice_types": [(it.value, it.name.replace('_', ' ').title()) for it in InvoiceTypes],
            "form": form,
            "item": "Invoice",
            "messages": get_flashed_messages(request),
        },
    )


@finance_router.post("/invoices/", response_class=HTMLResponse, name="finance:create-invoice")
async def create_invoice_view(
    request: Request,
    session: SessionDependency,
    user: dict = Depends(get_current_user_jinja),
):
    
    form = InvoiceForm(await request.form())

    if form.validate():
        try:
            invoice_data = InvoiceCreateSchema(
                manager_id=user['id'],
                branch_id=user['branch_id'],
                approved=False,
                amount=form.amount.data,
                type=form.type.data,
                description=form.description.data
            )
            invoice = await InvoiceService.create(invoice_data, session)
            set_flash_message(request, "Invoice created successfully.", "success")
        except Exception as e:
            set_flash_message(request, f"Error creating invoice data: {str(e)}", "error")
            return RedirectResponse(
                url=request.url_for('finance:get-invoices'),
                status_code=303
            )
    
    return RedirectResponse(
        url=request.url_for('finance:get-invoices'),
        status_code=303
    )


@finance_router.get('invoices/{invoice_id}/change', response_class=HTMLResponse, name="finance:update-invoice")
async def update_invoice_view(
    request: Request,
    session: SessionDependency,
    invoice_id: str,
    user: dict = Depends(get_current_user_jinja),
):
    
    try:
        invoice = await InvoiceService.update_status_invoice(invoice_id=invoice_id, session=session)
    except Exception as e:
        set_flash_message(request, f"Error was occured {str(e)}.", "error")
    
    return RedirectResponse(
        url=request.url_for('finance:get-invoices'),
        status_code=303
    )



@finance_router.get("/salaries/", response_class=HTMLResponse, name="finance:get-salaries")
async def get_salaries_view(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    user: dict = Depends(get_current_user_jinja),
):
    
    salaries = await SalaryService.get_all(session, commons)

    return templates.TemplateResponse(
        request=request,
        name="finance/salaries.html",
        context={
            "request": request,
            "user": user,
            "salaries": salaries,
        },
    )


