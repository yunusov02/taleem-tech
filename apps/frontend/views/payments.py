from fastapi import APIRouter, HTTPException, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.frontend.utils import require_login



payments = APIRouter()


@payments.get("/payments", response_class=HTMLResponse, name="payment:payment-list")
@require_login
async def get_all_payments(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency
):
    pass

    