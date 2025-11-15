from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi import Query

from apps.auth.utils import get_current_user_jinja
from apps.branch.schemas import BranchCreateSchema, BranchUpdateSchema
from apps.branch.service import BranchService
from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.frontend.forms.core import BranchCreateForm
from apps.frontend.utils import require_login, set_flash_message, get_flashed_messages
from apps.types import UserTypes
from apps.users.service import UserService

from ..config import templates


branch_router = APIRouter()

@branch_router.get("/branchs", response_class=HTMLResponse, name="branch:branch-list")
@require_login
async def get_branchs(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    user: dict = None
):

    branchs = await BranchService.get_all_branchs_by_centre(
        centre_id=user['centre_id'],
        session=session,
        commons=commons
    )

    form = await BranchCreateForm.create(user["centre_id"], session)


    return templates.TemplateResponse(
        request=request,
        name="core/branch_list.html",
        context={
            "branchs": branchs,
            "user": user,
            "form": form,
            "item": "Branch",
            "messages": get_flashed_messages(request)
        }
    )


@branch_router.post("/branchs/create", response_class=HTMLResponse, name="branch:branch-create")
async def create_branch(
    request: Request,
    session: SessionDependency,
    user: dict = Depends(get_current_user_jinja)
):
    if isinstance(user, RedirectResponse):
        return user
    
    if user.get("title") != "ceo":
        set_flash_message(request, "You can't create a branch", "error")
        return RedirectResponse(
            url=request.url_for("branch:branch-list"),
            status_code=status.HTTP_303_SEE_OTHER
        )
    
    form = BranchCreateForm(await request.form())
    managers = await UserService.get_users_by_centre(
        user["centre_id"], session, None, title=UserTypes.MANAGER
    )
    form.manager.choices = [(m.id, f"{m.first_name} {m.last_name}") for m in managers]
    
    
    if form.validate():
        branch_data = BranchCreateSchema.model_validate({
            "name": form.name.data,
            "location": form.location.data,
            "manager_id": form.manager.data,
            "centre_id": user["centre_id"]
        })

        new_branch = await BranchService.create(branch_data, session)
        set_flash_message(request, "Branch created successfully", "info")
    else:
        set_flash_message(request, "We can't validate branch data", "error")

    return RedirectResponse(
        url=request.url_for("branch:branch-list"),
        status_code=status.HTTP_303_SEE_OTHER
    )



@branch_router.put("/branch/{branch_id}", response_class=HTMLResponse, name="branch:branch_edit")
async def edit_branch(
    branch_id: str,
    request: Request,
    session: SessionDependency,
    user: dict = Depends(get_current_user_jinja)
):
    
    if isinstance(user, RedirectResponse):
        return user
    
    if user.get("title") != 'ceo':
        set_flash_message(request, "You can't edit branch", "error")
        return RedirectResponse(
            url=request.url_for("branch:branch-list"),
            status_code=status.HTTP_303_SEE_OTHER
        )
    
    branch = await BranchService.get_by_id(branch_id, session)

    if not branch:
        set_flash_message(request, "Branch Not found", "error")
        return RedirectResponse(
            url=request.url_for("branch:branch-list"),
            status_code=status.HTTP_303_SEE_OTHER
        )
    
    form = await request.form()

    if form:
        branch_data = BranchUpdateSchema.model_validate({
            "name": form.get("name"),
            "location": form.get('location'),
            "centre_id": user['centre_id'],
            "manager_id": form.get('manager')
        })

        branch_to_update = await BranchService.update(branch.id, branch_data, session)

        if branch_to_update is None:
            set_flash_message(request, "Branch Not Found", category="error")
            return RedirectResponse(
                url=request.url_for("branch:branch-list"),
                status_code=303
            )
        
        set_flash_message(request, "Branch Successfully updated", category="sucess")

        return templates.TemplateResponse(
            request=request,
            name=""
        )


        



