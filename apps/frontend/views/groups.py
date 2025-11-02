from fastapi import APIRouter, Depends, Request, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi import Query

from apps.auth.utils import get_current_user_jinja
from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.errors import ResourceNotFound
from apps.frontend.utils import require_login
from apps.group.groups.service import GroupService
from apps.hr.service import BranchEmployeesService

from ..config import templates
from ..forms.groups import GroupCreateForm

groups = APIRouter()



@groups.get("/groups", response_class=HTMLResponse, name="group:group-list")
@require_login
async def get_all_groups(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    user: dict = None,
):

    if user.get('branch_id') is not None:
        groups = await GroupService.get_groups_by_branch(user['branch_id'], session, commons)
    else:
        groups = await GroupService.get_groups_by_centre(user['centre_id'], session, commons)

    form = GroupCreateForm()

    return templates.TemplateResponse(
        request=request,
        name="groups/group_list.html",
        context={
            "groups": groups,
            "user": user,
            "form": form,
            "item": "Group"
        }
    )



@groups.get('/groups/{group_id}', response_class=HTMLResponse, name="group:group-detail")
async def get_group_detail(
    group_id: str,
    request: Request,
    session: SessionDependency,
    user: str = Depends(get_current_user_jinja)
):
    
    group = await GroupService.get_by_id(group_id, session)

    if group is None:
        ResourceNotFound("Group")
    
    return templates.TemplateResponse(
        request=request,
        name="groups/group_detail.html",
        context={
            "group": group,
            "user": user
        }
    )
