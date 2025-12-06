from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from apps.auth.utils import get_current_user_jinja
from apps.dependencies import SessionDependency, CommonParametersDependency

from apps.frontend.utils import require_login, set_flash_message, get_flashed_messages
from apps.frontend.config import templates

from apps.types import LeadStatus, LeadSource
from apps.marketing.schemas import (
    LeadCreateSchema,
    LeadUpdateSchema,
    LeadReadSchema
)
from apps.marketing.service import LeadService


lead_router = APIRouter()

@lead_router.get("/", response_class=HTMLResponse, name="lead:lead-list")
@require_login
async def get_all_leads(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    user: dict = None,
):

    my_leads = {} # LeadStatus: list[LeadReadSchema]] = {}

    for l in list(LeadStatus):
        if user.get('branch_id') is not None:
            leads = await LeadService.get_branch_leads(
                branch_id=user['branch_id'],
                session=session,
                commons=commons,
                lead_status=l            
            )
        else:
            leads = await LeadService.get_centre_leads(
                centre_id=user['centre_id'],
                session=session,
                commons=commons,
                lead_status=l
            )

        my_leads[l] = leads


    return templates.TemplateResponse(
        name="leads/lead_list.html",
        request=request,
        context={
            "request": request,
            "user": user,
            "leads": my_leads,
            "messages": get_flashed_messages(request)
        }
    )


@lead_router.post("/create", response_class=HTMLResponse, name="lead:lead-create")
@require_login
async def create_lead(
    request: Request,
    session: SessionDependency,
    user: dict = None,
):
    form = await request.form()
    lead_data = LeadCreateSchema(
        first_name=form.get("first_name"),
        last_name=form.get("last_name"),
        email=form.get("email"),
        phone_number=form.get("phone_number"),
        source=LeadSource(form.get("source")),
        status=LeadStatus.NEW,
        branch_id=user['branch_id'],
        centre_id=user['centre_id'],
        author_id=user['id']
    )

    await LeadService.create_lead(
        lead_data=lead_data,
        session=session
    )

    set_flash_message(request, "Lead created successfully.", "success")

    return RedirectResponse(
        url=request.url_for("lead:lead-list"),
        status_code=303
    )

