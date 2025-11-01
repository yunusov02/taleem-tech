from fastapi import APIRouter, Depends, Request, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi import Query

from apps.auth.utils import get_current_user_jinja
from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.errors import ResourceNotFound
from apps.group.groups.service import GroupService
from apps.hr.service import BranchEmployeesService

from ..config import templates

groups = APIRouter()



@groups.get("/groups", response_class=HTMLResponse, name="groups:group-list")
async def get_all_groups(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    user: str = Depends(get_current_user_jinja),
):

    user_branch = await BranchEmployeesService.get_employee_by_user_id(
        user_id=user['id'], session=session)
    
    if user_branch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    
    groups = await GroupService.get_groups_by_branch(branch_id=user_branch.branch_id, session=session, commons=commons)


    return templates.TemplateResponse(
        request=request,
        name="groups/group_list.html",
        context={
            "groups": groups,
            "user": user,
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
