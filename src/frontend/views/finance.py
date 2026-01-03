from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from src.apps.auth.utils import get_current_user_jinja
from src.apps.finance.schemas import (
    ExpenseCreateSchema,
    InvoiceCreateSchema,
    InvoiceUpdateSchema,
)
from src.apps.finance.service import ExpenseService, InvoiceService, SalaryService
from src.core.dependencies import CommonParametersDependency, SessionDependency
from src.core.errors import ResourceNotFound
from src.core.types import ExpenseCategory, InvoiceTypes, UserTypes
from src.frontend.config import templates
from src.frontend.forms.finance import ExpenseForm, InvoiceForm
from src.frontend.utils import get_flashed_messages, require_login, set_flash_message

finance_router = APIRouter()


@finance_router.get(
    "/invoices/", response_class=HTMLResponse, name="finance:get-invoices"
)
@require_login(roles=[UserTypes.CEO, UserTypes.MANAGER, UserTypes.ADMIN])
async def get_invoices_view(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    type: Optional[InvoiceTypes] = None,
    user: dict = Depends(get_current_user_jinja),
):

    if user.get("branch_id"):
        invoices = await InvoiceService.get_branch_invoices(
            branch_id=user["branch_id"],
            session=session,
            commons=commons,
            invoice_type=type,
        )
    else:
        invoices = await InvoiceService.get_centre_invocies(
            centre_id=user["centre_id"],
            session=session,
            commons=commons,
            invoice_type=type,
        )

    form = InvoiceForm()

    return templates.TemplateResponse(
        request=request,
        name="finance/invoices.html",
        context={
            "request": request,
            "user": user,
            "invoices": invoices,
            "invoice_types": [
                (it.value, it.name.replace("_", " ").title()) for it in InvoiceTypes
            ],
            "form": form,
            "item": "Invoice",
            "messages": get_flashed_messages(request),
            "commons": commons,
        },
    )


@finance_router.post(
    "/invoices/", response_class=HTMLResponse, name="finance:create-invoice"
)
@require_login(roles=[UserTypes.ADMIN, UserTypes.MANAGER])
async def create_invoice_view(
    request: Request,
    session: SessionDependency,
    user: dict = Depends(get_current_user_jinja),
):

    form = InvoiceForm(await request.form())

    if form.validate():
        try:
            invoice_data = InvoiceCreateSchema(
                manager_id=user["id"],
                author_id=user["id"],
                branch_id=user["branch_id"],
                amount=form.amount.data,
                type=form.type.data,
                description=form.description.data,
            )
            invoice = await InvoiceService.create(invoice_data, session)
            set_flash_message(request, "Invoice created successfully.", "success")
        except Exception as e:
            set_flash_message(request, f"Error creating invoice: {str(e)}", "error")
    else:
        # Show validation errors
        errors = ", ".join(
            [f"{field}: {', '.join(errs)}" for field, errs in form.errors.items()]
        )
        set_flash_message(request, f"Form validation failed: {errors}", "error")

    return RedirectResponse(
        url=request.url_for("finance:get-invoices"), status_code=303
    )


@finance_router.api_route(
    "invoices/{invoice_id}/edit",
    methods=["GET", "POST"],
    response_class=HTMLResponse,
    name="finance:update-invoice",
)
@require_login(roles=[UserTypes.ADMIN, UserTypes.MANAGER])
async def update_invoice_view(
    request: Request,
    session: SessionDependency,
    invoice_id: str,
    user: dict = Depends(get_current_user_jinja),
):

    invoice = await InvoiceService.get_by_id(invoice_id, session)
    if not invoice:
        set_flash_message(request, "Invoice not found.", "error")
        return RedirectResponse(
            url=request.url_for("finance:get-invoices"), status_code=303
        )

    if request.method == "POST":
        form = InvoiceForm(await request.form())
    else:
        form = InvoiceForm(obj=invoice)

    if request.method == "POST" and form.validate():
        try:
            invoice_data = InvoiceUpdateSchema(
                amount=form.amount.data,
                type=form.type.data,
                description=form.description.data,
                manager_id=user["id"],
                author_id=user["id"],
                approved=invoice.approved,
            )

            inv = await InvoiceService.update(invoice_id, invoice_data, session)

            set_flash_message(request, "Invoice updated successfully.", "success")
        except Exception as e:
            set_flash_message(
                request, f"Error updating invoice data: {str(e)}", "error"
            )
            return RedirectResponse(
                url=request.url_for("finance:get-invoices"), status_code=303
            )

        return RedirectResponse(
            url=request.url_for("finance:get-invoices"), status_code=303
        )

    return templates.TemplateResponse(
        request=request,
        name="finance/update_invoice.html",
        context={
            "request": request,
            "user": user,
            "form": form,
            "invoice": invoice,
        },
    )


@finance_router.get(
    "/invoices/{invoice_id}/delete",
    response_class=HTMLResponse,
    name="finance:-delete-invoice",
)
@require_login(roles=[UserTypes.MANAGER])
async def delete_invoice_view(
    request: Request,
    session: SessionDependency,
    invoice_id: str,
    user: dict = None,
):

    invoice = await InvoiceService.get_by_id(invoice_id, session)
    if not invoice:
        set_flash_message(request, "Invoice not found.", "error")
        return RedirectResponse(
            url=request.url_for("finance:get-invoices"), status_code=303
        )

    try:
        await InvoiceService.delete(invoice_id, session)
        set_flash_message(request, "Invoice deleted successfully.", "success")
    except Exception as e:
        set_flash_message(request, f"Error deleting invoice: {str(e)}", "error")

    return RedirectResponse(
        url=request.url_for("finance:get-invoices"), status_code=303
    )


# ================== Expanse Views =================== #


@finance_router.get(
    "/expenses/", response_class=HTMLResponse, name="finance:get-expenses"
)
@require_login(roles=[UserTypes.MANAGER])
async def get_expenses_view(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    expense_type: Optional[ExpenseCategory] = None,
    user: dict = None,
):

    if user.get("branch_id"):
        expenses = await ExpenseService.get_branch_expenses(
            branch_id=user["branch_id"],
            session=session,
            commons=commons,
            expense_type=expense_type,
        )
    else:
        expenses = await ExpenseService.get_centre_expenses(
            centre_id=user["centre_id"],
            session=session,
            commons=commons,
            expense_type=expense_type,
        )

    return templates.TemplateResponse(
        request=request,
        name="finance/expenses.html",
        context={
            "request": request,
            "user": user,
            "expenses": expenses,
            "item": "Expense",
            "expense_types": [
                (it.value, it.name.replace("_", " ").title()) for it in ExpenseCategory
            ],
            "form": ExpenseForm(),
            "messages": get_flashed_messages(request),
            "commons": commons,
        },
    )


@finance_router.get(
    "/expenses/{expense_id}/delete",
    response_class=HTMLResponse,
    name="finance:delete-expense",
)
@require_login(roles=[UserTypes.MANAGER])
async def delete_expense_view(
    request: Request,
    session: SessionDependency,
    expense_id: str,
    user: dict = None,
):

    expense = await ExpenseService.get_by_id(expense_id, session)
    if not expense:
        set_flash_message(request, "Expense not found.", "error")
        return RedirectResponse(
            url=request.url_for("finance:get-expenses"), status_code=303
        )

    try:
        await ExpenseService.delete(expense_id, session)
        set_flash_message(request, "Expense deleted successfully.", "success")
    except Exception as e:
        set_flash_message(request, f"Error deleting expense: {str(e)}", "error")

    return RedirectResponse(
        url=request.url_for("finance:get-expenses"), status_code=303
    )


@finance_router.post(
    "/expenses/", response_class=HTMLResponse, name="finance:create-expense"
)
@require_login(roles=[UserTypes.MANAGER])
async def create_expense_view(
    request: Request,
    session: SessionDependency,
    user: dict = Depends(get_current_user_jinja),
):
    form = ExpenseForm(await request.form())

    if form.validate():
        try:
            expense_data = ExpenseCreateSchema(
                name=form.name.data,
                amount=form.amount.data,
                frequency=form.frequency.data,
                category=form.category.data,
                description=form.description.data,
                active=form.active.data,
                branch_id=user["branch_id"],
            )
            expense = await ExpenseService.create(expense_data, session)
            set_flash_message(request, "Expense created successfully.", "success")
        except Exception as e:
            set_flash_message(request, f"Error creating expense: {str(e)}", "error")
    else:
        # Show validation errors
        errors = ", ".join(
            [f"{field}: {', '.join(errs)}" for field, errs in form.errors.items()]
        )
        set_flash_message(request, f"Form validation failed: {errors}", "error")

    return RedirectResponse(
        url=request.url_for("finance:get-expenses"), status_code=303
    )


@finance_router.get(
    "/expenses/{expense_id}/toggle",
    response_class=HTMLResponse,
    name="finance:toggle-expense",
)
@require_login(roles=[UserTypes.MANAGER])
async def toggle_expense_view(
    request: Request,
    session: SessionDependency,
    expense_id: str,
    user: dict = None,
):

    try:
        expense = await ExpenseService.toggle_expense_active(expense_id, session)
        set_flash_message(request, "Expense status toggled successfully.", "success")
    except Exception as e:
        set_flash_message(request, f"Error toggling expense status: {str(e)}", "error")

    return RedirectResponse(
        url=request.url_for("finance:get-expenses"), status_code=303
    )
