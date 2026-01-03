from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from src.apps.auth.utils import get_current_user_jinja
from src.apps.payments.payment.schemas import (
    PaymentCreateSchema,
    PaymentReadSchema,
    PaymentUpdateSchema,
)
from src.apps.payments.payment.service import PaymentService
from src.apps.student.schemas import (
    StudentDetailSchema,
    StudentInfoReadSchema,
    StudentReadSchema,
)
from src.apps.student.service import StudentService
from src.core.dependencies import CommonParametersDependency, SessionDependency
from src.core.types import PaymentStatus, PaymentTypes, UserTypes
from src.frontend.forms.payments import PaymentCreateForm
from src.frontend.utils import get_flashed_messages, require_login, set_flash_message

from ..config import templates

payment_router = APIRouter()


@payment_router.get("/", response_class=HTMLResponse, name="payment:payment-list")
@require_login()
async def get_all_payments(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    user: dict = None,
    payment_type: Optional[PaymentTypes] = Query(None),
):

    if user.get("branch_id") is not None:
        payments = await PaymentService.get_payments_by_branch(
            branch_id=user["branch_id"],
            session=session,
            commons=commons,
            payment_type=payment_type,
        )
    else:
        payments = await PaymentService.get_payments_by_centre(
            centre_id=user["centre_id"],
            session=session,
            commons=commons,
            payment_type=payment_type,
        )

    return templates.TemplateResponse(
        request=request,
        name="payments/payment_list.html",
        context={
            "user": user,
            "payments": payments,
            "messages": get_flashed_messages(request),
            "payment_types": [
                (pt.value, pt.name.replace("_", " ").title()) for pt in PaymentTypes
            ],
            "commons": commons,
        },
    )


@payment_router.get(
    "/student-payments/{student_id}",
    response_class=HTMLResponse,
    name="payment:student-payments",
)
@require_login()
async def get_student_payments(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    student_id: str,
    user: dict = None,
):

    student = await StudentService.get_by_id(student_id, session)

    if student is None:
        return HTMLResponse(content="Student not found", status_code=404)

    student_data = StudentDetailSchema(
        **StudentReadSchema.model_dump(student),
        branch=student.branch,
        info=(
            StudentInfoReadSchema.model_dump(student.info)
            if student.info is not None
            else None
        ),
    )

    payments = await PaymentService.get_payments_by_student(
        student_id=student.id, session=session, commons=None
    )
    payment_list = [PaymentReadSchema.model_validate(pay) for pay in payments]

    form = PaymentCreateForm()

    return templates.TemplateResponse(
        request=request,
        name="payments/student_payments.html",
        context={
            "student": student_data.model_dump(),
            "user": user,
            "payments": payment_list,
            "form": form,
            "item": "Payment",
            "active_tab": "payments",
            "messages": get_flashed_messages(request),
        },
    )


@payment_router.get(
    "/{payment_id}", response_class=HTMLResponse, name="payment:payment-detail"
)
@require_login()
async def payment_detail(
    request: Request, session: SessionDependency, payment_id: str, user: dict = None
):

    payment = await PaymentService.get_by_id(payment_id, session)

    return templates.TemplateResponse(
        request=request,
        name="payments/payment_detail.html",
        context={
            "user": user,
            "payment": payment,
            "editable": payment.created_at.date() == date.today(),
            "messages": get_flashed_messages(request),
        },
    )


@payment_router.post(
    "/create/{student_id}", response_class=HTMLResponse, name="payment:payment-create"
)
@require_login(roles=[UserTypes.MANAGER, UserTypes.ADMIN])
async def create_payment( 
    request: Request,
    session: SessionDependency,
    student_id: str,
    user: dict = Depends(get_current_user_jinja),
):

    if isinstance(user, RedirectResponse):
        return user

    if user.get("branch_id") is None:
        set_flash_message(request, "You can't create students", category="error")

    form = PaymentCreateForm(await request.form())

    if form.validate() and user.get("branch_id") is not None:
        try:
            payment_data = PaymentCreateSchema.model_validate(
                {
                    "amount": Decimal(form.amount.data),
                    "type": form.type.data,
                    "status": PaymentStatus.APPROVED,
                    "student_id": student_id,
                    "author_id": user["id"],
                    "branch_id": user["branch_id"],
                }
            )

            new_payment = await PaymentService.create(
                payment_data=payment_data, session=session
            )
            set_flash_message(request, "Payment created successfully.", "success")
            return RedirectResponse(
                request.url_for("payment:student-payments", student_id=student_id),
                status_code=303,
            )

        except Exception as e:
            set_flash_message(
                request, "An error occurred while creating the payment.", "error"
            )
            return RedirectResponse(
                request.url_for("payment:student-payments", student_id=student_id),
                status_code=303,
            )


@payment_router.get(
    "/cancel/{payment_id}", response_class=HTMLResponse, name="payment:payment-cancel"
)
@require_login(roles=[UserTypes.MANAGER])
async def cancel_payment(
    request: Request,
    session: SessionDependency,
    payment_id: str,
    user: dict = None,
):

    if isinstance(user, RedirectResponse):
        return user

    try:
        payment = await PaymentService.get_by_id(payment_id, session)

        if not payment:
            set_flash_message(request, "Payment not found.", "error")
            return RedirectResponse(
                request.url_for("payment:payment-list"), status_code=303
            )

        await PaymentService.cancel_payment(payment_id=payment_id, session=session)
        set_flash_message(request, "Payment canceled successfully.", "success")

    except Exception as e:
        set_flash_message(
            request, f"An error occurred while canceling the payment. {e}", "error"
        )

    return RedirectResponse(
        request.url_for("payment:payment-detail", payment_id=payment_id),
        status_code=303,
    )


@payment_router.api_route(
    "/edit/{payment_id}/",
    methods=["GET", "POST"],
    response_class=HTMLResponse,
    name="payment:payment-edit",
)
@require_login(roles=[UserTypes.MANAGER, UserTypes.ADMIN])
async def edit_payment_view(
    request: Request,
    session: SessionDependency,
    payment_id: str,
    user: dict = Depends(get_current_user_jinja),
):

    if isinstance(user, RedirectResponse):
        return user

    payment = await PaymentService.get_by_id(payment_id, session)

    if not payment:
        set_flash_message(request, "Payment not found.", "error")
        return RedirectResponse(
            request.url_for("payment:payment-list"), status_code=303
        )

    form = PaymentCreateForm(
        await request.form() if request.method == "POST" else None, obj=payment
    )

    if request.method == "POST" and form.validate():
        try:
            updated_payment = PaymentUpdateSchema(
                amount=Decimal(form.amount.data),
                type=form.type.data,
                status=payment.status,
                author_id=user["id"],
            )

            await PaymentService.update(payment_id, updated_payment, session)
            set_flash_message(request, "Payment updated successfully.", "success")
            return RedirectResponse(
                request.url_for("payment:payment-detail", payment_id=payment_id),
                status_code=303,
            )
        except Exception as e:
            set_flash_message(
                request, f"An error occurred while updating the payment: {e}", "error"
            )

    return templates.TemplateResponse(
        request=request,
        name="payments/payment_edit.html",
        context={
            "user": user,
            "form": form,
            "payment": payment,
            "messages": get_flashed_messages(request),
        },
    )
