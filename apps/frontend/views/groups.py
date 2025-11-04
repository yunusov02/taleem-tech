from fastapi import APIRouter, Depends, Request, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi import Query

from apps.auth.utils import get_current_user_jinja
from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.errors import ResourceNotFound
from apps.frontend.utils import get_flashed_messages, require_login, set_flash_message
from apps.group.groups.schemas import GroupDetailSchema, GroupTimesReadSchema
from apps.group.groups.service import GroupService, GroupTimesService
from apps.group.studentgroup.schemas import StudentGroupOnlyReadSchema
from apps.group.studentgroup.service import StudentGroupService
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

    form = await GroupCreateForm.create(user['branch_id'], user['centre_id'], session)

    return templates.TemplateResponse(
        request=request,
        name="groups/group_list.html",
        context={
            "groups": groups,
            "user": user,
            "form": form,
            "item": "Group",
            "messages": get_flashed_messages(request)
        }
    )



@groups.get('/groups/{group_id}', response_class=HTMLResponse, name="group:group-detail")
@require_login
async def get_group_detail(
    request: Request,
    session: SessionDependency,
    group_id: str,
    user: dict = None,
):
    
    group = await GroupService.get_by_id(group_id, session)

    if group is None:
        ResourceNotFound("Group")

    times = await GroupTimesService.get_group_times(group.id, session)

    group_detail = GroupDetailSchema(
        **group.__dict__,
        group_times=[GroupTimesReadSchema.model_validate(time) for time in times]
    )

    students = await StudentGroupService.get_group_students(group_id=group.id, session=session, commons=None)
    students = [StudentGroupOnlyReadSchema.model_validate(st) for st in students]
    
    return templates.TemplateResponse(
        request=request,
        name="groups/group_detail.html",
        context={
            "group": group_detail.model_dump(),
            "group_students": students,
            "attendance": {},
            "user": user
        }
    )



@groups.post("/groups/create", response_class=HTMLResponse, name="group:group-create")
async def create_group(
    request: Request,
    session: SessionDependency,
    user: dict = Depends(get_current_user_jinja)
):
    
    if isinstance(user, RedirectResponse):
        return user
    
    if user.get("branch_id") is None:
        set_flash_message(request, "You can't create a student", "error")
        return RedirectResponse(
            url=request.url_for("group:group-list"),
            status_code=status.HTTP_303_SEE_OTHER
        )
    
    form = GroupCreateForm(await request.form())

    if form.validate():
        set_flash_message(request, "Validated", "info")
    else:
        set_flash_message(request, "Not validated", "error")
    
    return RedirectResponse(
        url=request.url_for("group:group-list"),
        status_code=status.HTTP_303_SEE_OTHER
    )

