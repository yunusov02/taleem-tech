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
from apps.frontend.forms.leads import LeadForm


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

    for l in LeadStatus.lead_included():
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

    form = await LeadForm.create(centre_id=user['centre_id'],session=session)

    return templates.TemplateResponse(
        name="leads/lead_list.html",
        request=request,
        context={
            "request": request,
            "user": user,
            "leads": my_leads,
            "messages": get_flashed_messages(request),
            "form": form,
            "item": "Lead",
            "lead_status": list(LeadStatus),
        }
    )


@lead_router.post("/create", response_class=HTMLResponse, name="lead:lead-create")
@require_login
async def create_lead(
    request: Request,
    session: SessionDependency,
    user: dict = Depends(get_current_user_jinja),
):
    form = await request.form()

    lead_form = await LeadForm.create(centre_id=user['centre_id'], session=session, formdata=form)
    
    if not lead_form.validate():
        for field, errors in lead_form.errors.items():
            for error in errors:
                set_flash_message(request, f"Error in {field}: {error}", "error")
        return RedirectResponse(
            url=request.url_for("lead:lead-list"),
            status_code=303
        )


    try:
        lead_data = LeadCreateSchema(
            course_id=lead_form.course.data,
            status=LeadStatus(lead_form.status.data),
            source=LeadSource(lead_form.source.data),
            phone_number=lead_form.phone_number.data,
            notes=lead_form.notes.data,
            author_id=user['id'],
            branch_id=user.get('branch_id')
        )
        await LeadService.create(lead_data, session)

    except Exception as e:
        set_flash_message(request, f"Error creating lead: {str(e)}", "error")
        return RedirectResponse(
            url=request.url_for("lead:lead-list"),
            status_code=303
        )


    set_flash_message(request, "Lead created successfully.", "success")

    return RedirectResponse(
        url=request.url_for("lead:lead-list"),
        status_code=303
    )


@lead_router.get("/status/{lead_id}", response_class=HTMLResponse, name="lead:lead-change-status")
@require_login
async def change_lead_status(
    request: Request,
    session: SessionDependency,
    lead_id: str,
    user: dict = Depends(get_current_user_jinja),
):
    try:
        lead = await LeadService.get_by_id(lead_id, session)
        if not lead:
            set_flash_message(request, "Lead not found.", "error")
            return RedirectResponse(
                url=request.url_for("lead:lead-list"),
                status_code=303
            )
        
        lead = await LeadService.update_lead_status(lead_id, session)

    except Exception as e:
        set_flash_message(request, f"Error updating lead status: {str(e)}", "error")
        return RedirectResponse(
            url=request.url_for("lead:lead-list"),
            status_code=303
        )


    set_flash_message(request, "Lead status updated successfully.", "success")

    return RedirectResponse(
        url=request.url_for("lead:lead-list"),
        status_code=303
    )


@lead_router.get("/detail/{lead_id}", response_class=HTMLResponse, name="lead:lead-detail")
@require_login
async def lead_detail_view(
    request: Request,
    session: SessionDependency,
    lead_id: str,
    user: dict = Depends(get_current_user_jinja),
):
    lead = await LeadService.get_by_id(lead_id, session)
    if not lead:
        set_flash_message(request, "Lead not found.", "error")
        return RedirectResponse(
            url=request.url_for("lead:lead-list"),
            status_code=303
        )

    return templates.TemplateResponse(
        name="leads/lead_detail.html",
        request=request,
        context={
            "request": request,
            "user": user,
            "lead": lead,
            "messages": get_flashed_messages(request),
            "item": "Lead",
        }
    )