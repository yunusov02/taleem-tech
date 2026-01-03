from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse

from src.apps.auth.utils import get_current_user_jinja
from src.apps.branch.models import Branch
from src.apps.branch.schemas import BranchCreateSchema, BranchUpdateSchema
from src.apps.branch.service import BranchService
from src.apps.users.service import UserService
from src.core.dependencies import CommonParametersDependency, SessionDependency
from src.core.types import UserTypes
from src.frontend.forms.core import BranchCreateForm
from src.frontend.utils import (
    check_user,
    get_flashed_messages,
    require_login,
    set_flash_message,
)

from ..config import templates

branch_router = APIRouter()

@branch_router.get("/", response_class=HTMLResponse, name="branch:branch-list")
@require_login(roles=[UserTypes.CEO])
async def get_branchs(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    user: dict = None,
):
    
    print(user)

    branchs = await BranchService.get_all_branchs_by_centre(
        centre_id=user["centre_id"], session=session, commons=commons
    )

    form = await BranchCreateForm.create(user["centre_id"], session)

    return templates.TemplateResponse(
        request=request,
        name="branchs/branch_list.html",
        context={
            "branchs": branchs,
            "user": user,
            "form": form,
            "item": "Branch",
            "messages": get_flashed_messages(request),
        },
    )


@branch_router.post("/create", response_class=HTMLResponse, name="branch:branch-create")
@require_login(roles=[UserTypes.CEO])
async def create_branch(
    request: Request,
    session: SessionDependency,
    user: dict = Depends(get_current_user_jinja),
):

    check_user(request, user, "branch:branch-list", [UserTypes.CEO])

    form = BranchCreateForm(await request.form())
    managers = await UserService.get_users_by_centre(
        user["centre_id"], session, None, title=UserTypes.MANAGER
    )
    form.manager.choices = [(m.id, f"{m.first_name} {m.last_name}") for m in managers]

    if form.validate():
        try:
            branch_data = BranchCreateSchema.model_validate(
                {
                    "name": form.name.data,
                    "location": form.location.data,
                    "manager_id": form.manager.data,
                    "centre_id": user["centre_id"],
                }
            )

            new_branch = await BranchService.create(branch_data, session)

            set_flash_message(request, "New branch Created", "success")

        except HTTPException as ex:
            set_flash_message(request, ex.detail, "error")

    else:
        set_flash_message(request, "We can't validate branch data", "error")

    return RedirectResponse(
        url=request.url_for("branch:branch-list"), status_code=status.HTTP_303_SEE_OTHER
    )


@branch_router.api_route(
    "/edit/{branch_id}", methods=["GET", "POST"], name="branch:branch-edit"
)
@require_login(roles=[UserTypes.CEO])
async def edit_branch(
    request: Request,
    session: SessionDependency,
    branch_id: str,
    user: dict = Depends(get_current_user_jinja),
):
    check_user(request, user, "branch:branch-list", [UserTypes.CEO])

    branch = await BranchService.get_by_id(branch_id, session)

    if not branch:
        set_flash_message(request, "Branch not found", "error")
        return RedirectResponse(request.url_for("branch:branch-list"), 303)

    managers = await UserService.get_users_by_centre(
        user["centre_id"], session, None, title=UserTypes.MANAGER
    )

    if request.method == "GET":
        form = BranchCreateForm(obj=branch)
    else:
        form = BranchCreateForm(await request.form())

    form.manager.choices = [(m.id, f"{m.first_name} {m.last_name}") for m in managers]

    if request.method == "POST" and form.validate():

        try:
            branch_data = BranchUpdateSchema.model_validate(
                {
                    "name": form.name.data,
                    "location": form.location.data,
                    "manager_id": form.manager.data,
                }
            )

            branch_updated = await BranchService.update(branch_id, branch_data, session)
            set_flash_message(request, "Branch Updated Successfully", "success")
            return RedirectResponse(
                url=request.url_for("branch:branch-list"), status_code=303
            )

        except HTTPException as ex:
            set_flash_message(request, ex.detail, "error")

    return templates.TemplateResponse(
        request=request,
        name="branchs/branch_edit.html",
        context={
            "form": form,
            "user": user,
            "item": "Branch",
            "branch": branch,
            "messages": get_flashed_messages(request),
        },
    )


@branch_router.get(
    "/delete/{branch_id}", response_class=HTMLResponse, name="branch:branch-delete"
)
@require_login(roles=[UserTypes.CEO])
async def delete_branch(
    request: Request, session: SessionDependency, branch_id: str, user: dict = None
):      
    try:
        branch_to_delete = await BranchService.delete(branch_id, session)

        if branch_to_delete:
            set_flash_message(request, "Branch deleted", "success")

    except HTTPException as ex:
        set_flash_message(request, ex.detail, "error")

    return RedirectResponse(
        url=request.url_for("branch:branch-list"), status_code=status.HTTP_303_SEE_OTHER
    )
