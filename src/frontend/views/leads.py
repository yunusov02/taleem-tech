from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from src.apps.auth.utils import get_current_user_jinja
from src.apps.marketing.schemas import (
    LeadCreateSchema,
    LeadReadSchema,
    LeadUpdateSchema,
)
from src.apps.marketing.service import LeadLifeCycleService, LeadService
from src.core.dependencies import CommonParametersDependency, SessionDependency
from src.core.types import LeadSource, LeadStatus, UserTypes
from src.frontend.config import templates
from src.frontend.forms.leads import LeadForm
from src.frontend.utils import get_flashed_messages, require_login, set_flash_message

lead_router = APIRouter()


@lead_router.get("/", response_class=HTMLResponse, name="lead:lead-kanban")
@require_login()
async def get_lead_kanban(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    user: dict = None,
):

    my_leads = {}  # LeadStatus: list[LeadReadSchema]] = {}

    for l in list(LeadStatus):
        if user.get("branch_id") is not None:
            leads = await LeadService.get_branch_leads(
                branch_id=user["branch_id"],
                session=session,
                commons=commons,
                lead_status=l,
                active=True,
            )
        else:
            leads = await LeadService.get_centre_leads(
                centre_id=user["centre_id"],
                session=session,
                commons=commons,
                lead_status=l,
                active=True,
            )

        my_leads[l] = leads

    form = await LeadForm.create(centre_id=user["centre_id"], session=session)

    return templates.TemplateResponse(
        name="leads/lead_canban.html",
        request=request,
        context={
            "request": request,
            "user": user,
            "leads": my_leads,
            "messages": get_flashed_messages(request),
            "form": form,
            "item": "Lead",
            "lead_status": list(LeadStatus),
        },
    )


@lead_router.get("/list", response_class=HTMLResponse, name="lead:lead-list")
@require_login()
async def get_lead_list(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    lead_status: LeadStatus | None = None,
    user: dict = None,
):

    if user.get("branch_id") is not None:
        leads = await LeadService.get_branch_leads(
            branch_id=user["branch_id"],
            session=session,
            commons=commons,
            lead_status=lead_status,
        )
    else:
        leads = await LeadService.get_centre_leads(
            centre_id=user["centre_id"],
            session=session,
            commons=commons,
            lead_status=lead_status,
        )

    form = await LeadForm.create(centre_id=user["centre_id"], session=session)

    return templates.TemplateResponse(
        name="leads/lead_list.html",
        request=request,
        context={
            "request": request,
            "user": user,
            "leads": leads,
            "form": form,
            "item": "Lead",
            "messages": get_flashed_messages(request),
            "lead_statuses": [
                (status.value, status.value.replace("_", " ").title())
                for status in LeadStatus
            ],
            "commons": commons,
        },
    )


@lead_router.post("/create", response_class=HTMLResponse, name="lead:lead-create")
@require_login(roles=[UserTypes.MANAGER, UserTypes.ADMIN])
async def create_lead(
    request: Request,
    session: SessionDependency,
    user: dict = Depends(get_current_user_jinja),
):
    form = await request.form()

    lead_form = await LeadForm.create(
        centre_id=user["centre_id"], session=session, formdata=form
    )

    if not lead_form.validate():
        for field, errors in lead_form.errors.items():
            for error in errors:
                set_flash_message(request, f"Error in {field}: {error}", "error")
        return RedirectResponse(
            url=request.url_for("lead:lead-kanban"), status_code=303
        )

    try:
        lead_data = LeadCreateSchema(
            course_id=lead_form.course.data,
            status=LeadStatus(lead_form.status.data),
            source=LeadSource(lead_form.source.data),
            phone_number=lead_form.phone_number.data,
            name=lead_form.name.data,
            notes=lead_form.notes.data,
            author_id=user["id"],
            branch_id=user.get("branch_id"),
        )
        await LeadService.create(lead_data, session)

    except Exception as e:
        set_flash_message(request, f"Error creating lead: {str(e)}", "error")
        return RedirectResponse(
            url=request.url_for("lead:lead-kanban"), status_code=303
        )

    set_flash_message(request, "Lead created successfully.", "success")

    return RedirectResponse(url=request.url_for("lead:lead-kanban"), status_code=303)


@lead_router.get(
    "/status/{lead_id}", response_class=HTMLResponse, name="lead:lead-change-status"
)
@require_login(roles=[UserTypes.MANAGER, UserTypes.ADMIN])
async def change_lead_status(
    request: Request,
    session: SessionDependency,
    lead_id: str,
    user: dict = None,
):
    try:
        lead = await LeadService.update_lead_status(lead_id, session)

    except Exception as e:
        set_flash_message(request, f"Error updating lead status: {str(e)}", "error")
        return RedirectResponse(
            url=request.url_for("lead:lead-kanban"), status_code=303
        )

    set_flash_message(request, "Lead status updated successfully.", "success")

    return RedirectResponse(url=request.url_for("lead:lead-kanban"), status_code=303)


@lead_router.get(
    "/detail/{lead_id}", response_class=HTMLResponse, name="lead:lead-detail"
)
@require_login()
async def lead_detail_view(
    request: Request,
    session: SessionDependency,
    lead_id: str,
    user: dict = None,
):
    try:
        lead = await LeadService.get_by_id(lead_id, session)
    except Exception as e:
        set_flash_message(request, f"Error fetching lead details: {str(e)}", "error")
        return RedirectResponse(
            url=request.url_for("lead:lead-kanban"), status_code=303
        )

    lead_lifecycle = await LeadLifeCycleService.get_lead_lifecycles(lead_id, session)
    return templates.TemplateResponse(
        name="leads/lead_detail.html",
        request=request,
        context={
            "request": request,
            "user": user,
            "lead": lead,
            "lead_lifecycle": lead_lifecycle,
            "messages": get_flashed_messages(request),
            "item": "Lead",
        },
    )


@lead_router.get(
    "/invalid/{lead_id}", response_class=HTMLResponse, name="lead:lead-mark-invalid"
)
@require_login(roles=[UserTypes.MANAGER, UserTypes.ADMIN])
async def mark_lead_invalid(
    request: Request,
    session: SessionDependency,
    lead_id: str,
    user: dict = None,
):
    try:
        lead = await LeadService.invalid_lead(lead_id, session)

    except Exception as e:
        set_flash_message(request, f"Error marking lead as invalid: {str(e)}", "error")
        return RedirectResponse(
            url=request.url_for("lead:lead-kanban"), status_code=303
        )

    set_flash_message(request, "Lead marked as invalid successfully.", "success")

    return RedirectResponse(
        url=request.url_for("lead:lead-detail", lead_id=lead_id), status_code=303
    )


@lead_router.get(
    "/lost/{lead_id}", response_class=HTMLResponse, name="lead:lead-mark-lost"
)
@require_login(roles=[UserTypes.MANAGER, UserTypes.ADMIN])
async def mark_lead_lost(
    request: Request,
    session: SessionDependency,
    lead_id: str,
    user: dict = None,
):
    try:
        lead = await LeadService.lose_lead(lead_id, session)

    except Exception as e:
        set_flash_message(request, f"Error marking lead as lost: {str(e)}", "error")
        return RedirectResponse(
            url=request.url_for("lead:lead-kanban"), status_code=303
        )

    set_flash_message(request, "Lead marked as lost successfully.", "success")

    return RedirectResponse(
        url=request.url_for("lead:lead-detail", lead_id=lead_id), status_code=303
    )


@lead_router.api_route(
    "/update/{lead_id}",
    methods=["GET", "POST"],
    response_class=HTMLResponse,
    name="lead:lead-update",
)
@require_login(roles=[UserTypes.MANAGER, UserTypes.ADMIN])
async def update_lead_view(
    request: Request,
    session: SessionDependency,
    lead_id: str,
    user: dict = Depends(get_current_user_jinja),
):

    lead = await LeadService.get_by_id(lead_id, session)
    if not lead:
        set_flash_message(request, "Lead not found.", "error")
        return RedirectResponse(
            url=request.url_for("lead:lead-kanban"), status_code=303
        )

    form = await LeadForm.create(
        centre_id=user["centre_id"],
        session=session,
        formdata=await request.form() if request.method == "POST" else None,
        obj=lead,
    )

    if request.method == "POST" and form.validate():

        try:
            lead_data = LeadUpdateSchema(
                course_id=form.course.data,
                status=lead.status,
                source=LeadSource(form.source.data),
                phone_number=form.phone_number.data,
                name=form.name.data,
                notes=form.notes.data,
            )
            await LeadService.update(lead_id, lead_data, session)

            set_flash_message(request, "Lead updated successfully.", "success")
            return RedirectResponse(
                url=request.url_for("lead:lead-detail", lead_id=lead_id),
                status_code=303,
            )

        except Exception as e:
            set_flash_message(request, f"Error updating lead: {str(e)}", "error")

    return templates.TemplateResponse(
        name="leads/lead_update.html",
        request=request,
        context={
            "request": request,
            "user": user,
            "lead": lead,
            "form": form,
            "messages": get_flashed_messages(request),
            "item": "Lead",
        },
    )


@lead_router.get("/funnel", response_class=HTMLResponse, name="lead:lead-funnel")
@require_login(roles=[UserTypes.MANAGER, UserTypes.ADMIN])
async def lead_funnel_view(
    request: Request,
    session: SessionDependency,
    # start_date: date | None = None,
    # end_date: date | None = None,
    user: dict = Depends(get_current_user_jinja),
):

    if user.get("branch_id") is not None:
        lead_funnel_data = await LeadLifeCycleService.lead_funnel(
            branch_id=user["branch_id"], session=session
        )
        lead_converted_sources = await LeadService.lead_converted_source(
            branch_id=user["branch_id"], session=session
        )
    else:
        lead_funnel_data = {}
        lead_converted_sources = {}
    return templates.TemplateResponse(
        name="leads/lead_funnel.html",
        request=request,
        context={
            "request": request,
            "user": user,
            "messages": get_flashed_messages(request),
            "lead_funnel_data": lead_funnel_data,
            "lead_converted_sources": lead_converted_sources,
        },
    )
