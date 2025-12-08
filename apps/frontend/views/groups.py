from datetime import date, datetime
from typing import Optional
from fastapi import APIRouter, Depends, Request, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi import Query
from werkzeug.datastructures import MultiDict

from apps.auth.utils import get_current_user_jinja
from apps.course.service import CourseService
from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.errors import ResourceNotFound
from apps.frontend.utils import check_user, get_flashed_messages, require_login, set_flash_message

from apps.group.groups.schemas import (
    GroupCreateSchema, 
    GroupDetailSchema, 
    GroupUpdateSchema,
    GroupTimesCreateSchema, 
    GroupTimesReadSchema,
    GroupTimesUpdateSchema
)

from apps.group.groups.service import GroupService, GroupTimesService
from apps.group.studentgroup.schemas import GroupStudentsOnlyReadSchema, StudentGroupOnlyReadSchema
from apps.group.studentgroup.service import StudentGroupService
from apps.hr.service import BranchEmployeesService
from apps.lessons.schemas import LessonDetailSchema
from apps.lessons.service import AttendanceService, LessonStudentService, LessonsService
from apps.room.service import RoomService
from apps.types import UserTypes, WeekDays

from ..config import templates
from ..forms.groups import GroupCreateForm, GroupTimeCreateForm

groups = APIRouter()


@groups.get("/", response_class=HTMLResponse, name="group:group-list")
@require_login
async def get_all_groups(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    week_days: Optional[WeekDays] = Query(None),
    user: dict = None,
):

    if user.get('branch_id') is not None:
        groups = await GroupService.get_groups_by_branch(user['branch_id'], session, commons, week_days)
    else:
        groups = await GroupService.get_groups_by_centre(user['centre_id'], session, commons, week_days)

    form = await GroupCreateForm.create(user['branch_id'], user['centre_id'], session)

    return templates.TemplateResponse(
        request=request,
        name="groups/group_list.html",
        context={
            "groups": groups,
            "user": user,
            "form": form,
            "week_days": [(d.value, d.name.title()) for d in WeekDays],
            "item": "Group",
            "messages": get_flashed_messages(request)
        }
    )



@groups.get('/{group_id}', response_class=HTMLResponse, name="group:group-detail")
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

    studentgroups = await StudentGroupService.get_group_students(group_id=group.id, session=session, commons=None)
    students = [GroupStudentsOnlyReadSchema.model_validate(st) for st in studentgroups]

    attendance_table = await AttendanceService.get_attendance_table(
        group_id=group.id,
        start_date=None,
        end_date=None,
        session=session
    )

    new_attendance = {}
    
    today = WeekDays.from_int(date.today().weekday())
    for time in times:
        if time.week_days == today.value:
            lesson = await LessonsService.get_today_lesson(group_id, session)
            new_attendance["lesson_id"] = lesson.id if lesson else None
            new_attendance['can_create'] = True if lesson else False

            oclock = datetime.now().time()
            if time.start_time < oclock < time.end_time:
                new_attendance['on_time'] = True
            else:
                new_attendance['on_time'] = False
            break
    else:
        new_attendance['can_create'] = False
    
    
    return templates.TemplateResponse(
        request=request,
        name="groups/group_detail.html",
        context={
            "group": group_detail.model_dump(),
            "group_students": students,
            "attendane_table": attendance_table,
            "user": user,
            "messages": get_flashed_messages(request),
            "form": GroupTimeCreateForm(),
            "item": "schedule",
            "new_attendance": new_attendance
        }
    )


@groups.post("/create", response_class=HTMLResponse, name="group:group-create")
async def create_group(
    request: Request,
    session: SessionDependency,
    user: dict = Depends(get_current_user_jinja)
):
    
    if isinstance(user, RedirectResponse):
        return user
    
    if user.get("branch_id") is None:
        set_flash_message(request, "You can't create a group", "error")
        return RedirectResponse(
            url=request.url_for("group:group-list"),
            status_code=status.HTTP_303_SEE_OTHER
        )
    
    form = await GroupCreateForm.create(
        user['branch_id'], 
        user['centre_id'], 
        session, 
        formdata=await request.form()
    )

    if not form.validate():
        for err in form.errors.values():
            set_flash_message(request, err, "error")
            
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
    

@groups.api_route("/edit/{group_id}", methods=["GET", "POST"], response_class=HTMLResponse, name="group:group-edit")
async def group_edit(
    request: Request,
    session: SessionDependency,
    group_id: str,
    user: dict = Depends(get_current_user_jinja)
):
    check_user(request, user, "group:group-list", [UserTypes.CEO, UserTypes.ADMIN, UserTypes.MANAGER])

    group = await GroupService.get_by_id(group_id, session)

    if not group:
        set_flash_message(request, "Group Not found", "error")
        return RedirectResponse(request.url_for("group:group-list"), 303)
    
    if user.get("branch_id") is None:
        set_flash_message(request, "You can't create a group", "error")
        return RedirectResponse(
            url=request.url_for("group:group-list"),
            status_code=status.HTTP_303_SEE_OTHER
        )
        
    if request.method == "GET":
        form = await GroupCreateForm.create(user['branch_id'], user['centre_id'], session, obj=group)
    else:
        form = await GroupCreateForm.create(user['branch_id'], user['centre_id'], session, formdata=await request.form())

    if request.method == "POST" and form.validate():
        
        try:
            group_to_update = GroupUpdateSchema.model_validate({
                "name": form.name.data,
                "payment_type": form.payment_type.data,
                "amount": form.amount.data,
                "started_date": form.started_date.data,
                "end_date": form.end_date.data,
                "course_id": form.course.data,
                "room_id": form.room.data,
                "teacher_id": form.teacher.data,
                "author_id": user['id'],
            })

            group = await GroupService.update(group.id, group_to_update, session)

            set_flash_message(request, "Group Successfully Edited", "success")
            return RedirectResponse(request.url_for('group:group-detail', group_id=group_id), 303)

        except HTTPException as ex:
            set_flash_message(request, ex.detail, "error")

    return templates.TemplateResponse(
        request=request,
        name='groups/group_edit.html',
        context={
            "item": "Group",
            "user": user,
            "form": form,
            "group": group,
            "messages": get_flashed_messages(request)
        }
    )


@groups.get("/delete/{group_id}", response_class=HTMLResponse, name="group:group-delete")
async def delete_group(
    request: Request,
    session: SessionDependency,
    group_id: str,
    user: dict = Depends(get_current_user_jinja)
):
    
    check_user(request, user, "group:group-list", [UserTypes.CEO, UserTypes.ADMIN, UserTypes.MANAGER])

    try:
        group_to_delete = await GroupService.delete(group_id, session)

        if group_to_delete:
            set_flash_message(request, "Group Deleted Successfully", "success")
            return RedirectResponse(request.url_for("group:group-list"), 303)
        
    except HTTPException as ex:
        set_flash_message(request, ex.detail, "error")
        return RedirectResponse(request.url_for("group:group-detail", group_id=group_id), 303)


# ======================
# GroupTime
# ======================

@groups.post("/grouptime/{group_id}/", response_class=HTMLResponse, name="group:grouptime-create")
async def create_group_times(
    request: Request,
    session: SessionDependency,
    group_id: str,
    user: dict = Depends(get_current_user_jinja)
):

    check_user(request, user, "group:group-list", [UserTypes.CEO, UserTypes.ADMIN, UserTypes.MANAGER])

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
        for err in form.errors.values():
            set_flash_message(request, err, "error")

    return RedirectResponse(
        url=request.url_for("group:group-detail", group_id=group_id),
        status_code=status.HTTP_303_SEE_OTHER
    )


@groups.api_route("/grouptime/edit/{grouptime_id}", methods=['GET', 'POST'], response_class=HTMLResponse, name="group:grouptime-edit")
async def edit_group_time(
    request: Request,
    session: SessionDependency,
    grouptime_id: str,
    user: dict = Depends(get_current_user_jinja)
):
    
    check_user(request, user, "group:group-list", [UserTypes.CEO, UserTypes.ADMIN, UserTypes.MANAGER])

    grouptime = await GroupTimesService.get_by_id(grouptime_id, session)

    if not grouptime:
        set_flash_message(request, "Group Time Not Found", "error")
        return RedirectResponse(request.url_for('group:group-list'), 303)
    
    if request.method == "GET":
        data = {
            "start_time": grouptime.start_time,
            "end_time": grouptime.end_time,
            "week_days": grouptime.week_days.split(",")
        }
        form = GroupTimeCreateForm(data=data)
    else:
        raw_form = await request.form()
        form = GroupTimeCreateForm(formdata=MultiDict(raw_form))


    if request.method == "POST" and form.validate():

        gr_times = [
            GroupTimesUpdateSchema.model_validate({
                "start_time": form.start_time.data,
                "end_time": form.end_time.data,
                "week_days": day
            }) for day in form.week_days.data
        ]
    
        try:
            for grouptime_data in gr_times:
                updated_grouptime = await GroupTimesService.update(grouptime_id, grouptime_data, session)
            
            set_flash_message(request, "Successfully updated", "success")
        except HTTPException as ex:
            set_flash_message(request, ex.detail, "error")

        return RedirectResponse(url=request.url_for('group:group-detail', group_id=grouptime.group_id), status_code=303)
    
    return templates.TemplateResponse(
        request,
        "groups/grouptime_edit.html",
        context={
            "item": "GroupTime",
            "user": user,
            "form": form,
            "grouptime": grouptime
        }
    )

@groups.get("/grouptime/delete/{grouptime_id}", response_class=HTMLResponse, name="group:grouptime-delete")
async def delete_grouptime(
    request: Request,
    session: SessionDependency,
    grouptime_id: str,
    user: dict = Depends(get_current_user_jinja)
):
    
    check_user(request, user, "group:group-list", [UserTypes.CEO, UserTypes.ADMIN, UserTypes.MANAGER])

    grouptime = await GroupTimesService.get_by_id(grouptime_id, session)

    if not grouptime:
        set_flash_message(request, "Group Time Not Found", "error")
        return RedirectResponse(url=request.url_for("group:group-list"), status_code=303)

    try:
        grouptime_to_delete = await GroupTimesService.delete(grouptime_id, session)
        if grouptime_to_delete:
            set_flash_message(request, "GroupTime Deleted", "success")
            return RedirectResponse(url=request.url_for('group:group-detail', group_id=grouptime.group_id))
    except HTTPException as ex:
        set_flash_message(request, ex.detail, "error")
    except Exception as e:
        set_flash_message(request, "There was an error try again", "error")

    return RedirectResponse(url=request.url_for("group:group-list"), status_code=303)
    


