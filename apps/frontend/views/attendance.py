from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from apps.auth.utils import get_current_user_jinja
from apps.auth.utils import get_current_user_jinja
from apps.dependencies import SessionDependency, CommonParametersDependency

from apps.frontend.utils import require_login, set_flash_message
from apps.group.groups.service import GroupService
from apps.lessons.service import LessonsService, LessonStudentService, AttendanceService
from apps.frontend.config import templates
from apps.frontend.forms.attendance import AttendanceForm, AttendanceChangeForm


attendance_router = APIRouter()


@attendance_router.get('/{group_id}', response_class=HTMLResponse, name="attendance:get-attendance")
@require_login
async def get_attendance_view(
    request: Request,
    session: SessionDependency,
    group_id: str,
    user: dict = None,
):

    group = await GroupService.get_by_id(group_id, session)
    form = await AttendanceForm.create(group_id, session)

    return templates.TemplateResponse(
        request= request,
        name="groups/attendance.html",
        context= {
            "request": request,
            "user": user,
            "form": form,
            "group": group,
            "group_id": group_id,
        },
    )


@attendance_router.post('/{group_id}', response_class=HTMLResponse, name="attendance:make-attendance")
async def make_attendance_view(
    request: Request,
    session: SessionDependency,
    group_id: str,
    user: dict = Depends(get_current_user_jinja)
):

    form = await AttendanceForm.create(
        group_id, session, await request.form()
    )

    if form.validate():
        print(form.data)
        set_flash_message(request, "Attendance recorded successfully.", "success")
    else:
        set_flash_message(request, "There were errors in the form. Please correct them and try again.", "error")

    return RedirectResponse(
        url=request.url_for('group:group-detail', group_id=group_id),
        status_code=303
    )


@attendance_router.get('/change/{lesson_student_id}', response_class=HTMLResponse, name="attendance:change_attendance")
@require_login
async def change_attendance_view(
    request: Request,
    session: SessionDependency,
    lesson_student_id: str,
    user: dict = None,
):

    form = await AttendanceChangeForm.create(lesson_student_id, session)
    return templates.TemplateResponse(
        "attendance/change_attendance.html",
        {
            "request": request,
            "user": user,
            "form": form,
            "lesson_student_id": lesson_student_id,
        },
    )




