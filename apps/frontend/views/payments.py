from typing import Optional
from fastapi import APIRouter, HTTPException, Depends, Request, Query
from fastapi.responses import HTMLResponse, RedirectResponse

from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.frontend.utils import require_login
from apps.payments.payment.service import PaymentService
from apps.auth.utils import get_current_user_jinja
from apps.types import PaymentTypes

from ..config import templates


payments = APIRouter()


@payments.get("/payments", response_class=HTMLResponse, name="payment:payment-list")
@require_login
async def get_all_payments(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    user: dict = None,
    payment_type: Optional[PaymentTypes] = Query(None)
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
        },
    )


@payments.get(
    "/payments/{payment_id}", response_class=HTMLResponse, name="payment:payment-detail"
)
@require_login
async def payment_detail(
    request: Request, session: SessionDependency, payment_id: str, user: dict = None
):

    payment = await PaymentService.get_by_id(payment_id, session)

    return templates.TemplateResponse(
        request=request,
        name="payments/payment_detail.html",
        context={"user": user, "payment": payment},
    )


@payments.post(
    "/payments/create", response_class=HTMLResponse, name="payment:payment-create"
)
async def create_payment(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    user: str = Depends(get_current_user_jinja),
):
    pass
