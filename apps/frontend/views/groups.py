from fastapi import APIRouter, Depends, Request, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi import Query

from apps.auth.utils import get_current_user_jinja
from apps.course.service import CourseService
from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.errors import ResourceNotFound
from apps.frontend.utils import get_flashed_messages, require_login, set_flash_message
from apps.group.groups.schemas import GroupCreateSchema, GroupDetailSchema, GroupTimesCreateSchema, GroupTimesReadSchema
from apps.group.groups.service import GroupService, GroupTimesService
from apps.group.studentgroup.schemas import GroupStudentsOnlyReadSchema, StudentGroupOnlyReadSchema
from apps.group.studentgroup.service import StudentGroupService
from apps.hr.service import BranchEmployeesService
from apps.room.service import RoomService
from apps.types import UserTypes

from ..config import templates
from ..forms.groups import GroupCreateForm, GroupTimeCreateForm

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
    students = [GroupStudentsOnlyReadSchema.model_validate(st) for st in students]
    
    return templates.TemplateResponse(
        request=request,
        name="groups/group_detail.html",
        context={
            "group": group_detail.model_dump(),
            "group_students": students,
            "attendance": {},
            "user": user,
            "messages": get_flashed_messages(request),
            "form": GroupTimeCreateForm(),
            "item": "schedule"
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
    courses = await CourseService.get_course_by_centre_mixed(user["centre_id"], session)
    rooms = await RoomService.get_rooms_by_branch(user["branch_id"], session, None)
    teachers = await BranchEmployeesService.get_employees_by_branch(user["branch_id"], session, None, UserTypes.TEACHER)
    
    form.course.choices = [(cr.id, cr.name) for cr in courses]
    form.room.choices = [(r.id, r.name) for r in rooms]
    form.teacher.choices = [(t.employee.id, f"{t.employee.first_name} {t.employee.last_name}") for t in teachers]

    if not form.validate():
        set_flash_message(request, "Form not validated", "error")
        return RedirectResponse(
            url=request.url_for("group:group-list"),
            status_code=status.HTTP_303_SEE_OTHER
        )

    group_data = GroupCreateSchema.model_validate({
        "name": form.name.data,
        "payment_type": form.payment_type.data,
        "amount": form.amount.data,
        "started_date": form.started_date.data,
        "end_date": form.end_date.data,
        "course_id": form.course.data,
        "room_id": form.room.data,
        "teacher_id": form.teacher.data,
        "branch_id": user['branch_id'],
        "author_id": user['id'],
    })

    try:
        new_group = await GroupService.create(group_data, session)
        set_flash_message(request, "New Group Created", "info")

        return RedirectResponse(
            url=request.url_for("group:group-detail", group_id=new_group.id),
            status_code=status.HTTP_303_SEE_OTHER
        )

    except Exception as e:
        print(f"Error creating group: {e}")
        set_flash_message(request, f"Error: {e}", "error")

        return RedirectResponse(
            url=request.url_for("group:group-list"),
            status_code=status.HTTP_303_SEE_OTHER
        )


@groups.post("/group/{group_id}/times/create", response_class=HTMLResponse, name="group:grouptime-create")
async def creategroup_times(
    request: Request,
    session: SessionDependency,
    group_id: str,
    user: dict = Depends(get_current_user_jinja)
):
    if isinstance(user, RedirectResponse):
        return user

    form = GroupTimeCreateForm(await request.form())

    if form.validate():

        grouptimes = []

        for day in form.week_days.data:
            grouptime = GroupTimesCreateSchema.model_validate({
                "group_id": group_id,
                "start_time": form.start_time.data,
                "end_time": form.end_time.data,
                "week_days": day
            })

            grouptimes.append(grouptime)

        try:
            for gr_time in grouptimes:
                time = await GroupTimesService.create(gr_time, session)

            set_flash_message(request, "Group Times Created", "info")
        except Exception as e:
            set_flash_message(request, "There was an error while creating times", "error")
        
    else:
        print("Errors:", form.errors)
        set_flash_message(request, "Not validated", "error")

    return RedirectResponse(
        url=request.url_for("group:group-detail", group_id=group_id),
        status_code=status.HTTP_303_SEE_OTHER
    )

