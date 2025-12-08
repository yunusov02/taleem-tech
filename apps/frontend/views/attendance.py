from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from apps.auth.utils import get_current_user_jinja
from apps.auth.utils import get_current_user_jinja
from apps.dependencies import SessionDependency, CommonParametersDependency

from apps.frontend.utils import get_flashed_messages, require_login, set_flash_message
from apps.group.groups.service import GroupService
from apps.lessons.schemas import AttendanceSchema, AttendanceStudentSchema
from apps.lessons.service import LessonsService, LessonStudentService, AttendanceService
from apps.frontend.config import templates
from apps.frontend.forms.attendance import AttendanceForm, AttendanceChangeForm
from apps.types import AttendanceType


attendance_router = APIRouter()


@attendance_router.get('/{lesson_id}', response_class=HTMLResponse, name="attendance:get-attendance")
@require_login
async def get_attendance_view(
    request: Request,
    session: SessionDependency,
    lesson_id: str,
    user: dict = None,
):
    
    lesson = await LessonsService.get_by_id(lesson_id, session)
    if not lesson:
        set_flash_message(request, "Lesson not found.", "error")
        return RedirectResponse(
            url=request.url_for('group:group-list'),
            status_code=303
        )

    group = await GroupService.get_by_id(lesson.group_id, session)
    form = await AttendanceForm.create(lesson.group_id, session)

    return templates.TemplateResponse(
        request= request,
        name="groups/attendance.html",
        context= {
            "request": request,
            "user": user,
            "form": form,
            "group": group,
            "lesson_id": lesson.id,
            "messages": get_flashed_messages(request),
        },
    )


@attendance_router.post('/{lesson_id}', response_class=HTMLResponse, name="attendance:make-attendance")
async def make_attendance_view(
    request: Request,
    session: SessionDependency,
    lesson_id: str,
    user: dict = Depends(get_current_user_jinja)
): 
    lesson = await LessonsService.get_by_id(lesson_id, session)
    if not lesson:
        set_flash_message(request, "Lesson not found.", "error")
        return RedirectResponse(
            url=request.url_for('group:group-list'),
            status_code=303
        )

    form = await AttendanceForm.create(lesson.group_id, session, await request.form())

    if not form.validate():
        for er in form.errors.values():
            print(er)
            set_flash_message(request, er, "error")
        return RedirectResponse(
            url=request.url_for('attendance:get-attendance', lesson_id=lesson.id),
            status_code=303
        )
    
    try:
        students = []
        for student_id, here in form.data.items():
            if student_id == "csrf_token" or student_id == "teacher":
                continue
            
            here = AttendanceType.HERE if here == True else AttendanceType.ABSENT

            students.append(AttendanceStudentSchema(id=student_id, here=here))

        attendance_data = AttendanceSchema(
            lesson_id=lesson.id,
            teacher_id=form.teacher.data,
            students=students
        )

        await AttendanceService.make_attendance(attendance_data, session)
        set_flash_message(request, "Attendance recorded successfully.", "info")

    except Exception as e:
        set_flash_message(request, f"An error occurred while processing attendance: {e}", "error")
        return RedirectResponse(
            url=request.url_for('attendance:get-attendance', lesson_id=lesson.id),
            status_code=303
        )

    return RedirectResponse(
        url=request.url_for('group:group-detail', group_id=lesson.group_id),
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




