from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from src.apps.auth.utils import get_current_user_jinja
from src.apps.group.groups.service import GroupService
from src.apps.lessons.schemas import (
    AttendanceCreateSchema,
    AttendanceStudentSchema,
    AttendanceUpdateSchema,
    LessonReadSchema,
)
from src.apps.lessons.service import (
    AttendanceService,
    LessonsService,
    LessonStudentService,
)
from src.apps.student.service import StudentService
from src.core.dependencies import CommonParametersDependency, SessionDependency
from src.core.types import AttendanceType, UserTypes
from src.frontend.config import templates
from src.frontend.forms.attendance import AttendanceForm
from src.frontend.utils import get_flashed_messages, require_login, set_flash_message

attendance_router = APIRouter()


@attendance_router.get(
    "/{lesson_id}", response_class=HTMLResponse, name="attendance:get-attendance"
)
@require_login(roles=[UserTypes.TEACHER, UserTypes.MANAGER, UserTypes.ADMIN])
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
            url=request.url_for("group:group-list"), status_code=303
        )

    group = await GroupService.get_by_id(lesson.group_id, session)
    form = await AttendanceForm.create(lesson.group_id, session)

    return templates.TemplateResponse(
        request=request,
        name="attendance/create_attendance.html",
        context={
            "request": request,
            "user": user,
            "form": form,
            "group": group,
            "lesson_id": lesson.id,
            "messages": get_flashed_messages(request),
        },
    )


@attendance_router.post(
    "/{lesson_id}", response_class=HTMLResponse, name="attendance:make-attendance"
)
@require_login(roles=[UserTypes.TEACHER, UserTypes.MANAGER, UserTypes.ADMIN])
async def make_attendance_view(
    request: Request,
    session: SessionDependency,
    lesson_id: str,
    user: dict = Depends(get_current_user_jinja),
):
    lesson = await LessonsService.get_by_id(lesson_id, session)
    if not lesson:
        set_flash_message(request, "Lesson not found.", "error")
        return RedirectResponse(
            url=request.url_for("group:group-list"), status_code=303
        )

    form = await AttendanceForm.create(lesson.group_id, session, await request.form())

    if not form.validate():
        for er in form.errors.values():
            print(er)
            set_flash_message(request, er, "error")
        return RedirectResponse(
            url=request.url_for("attendance:get-attendance", lesson_id=lesson.id),
            status_code=303,
        )

    try:
        students = []
        for student_id, here in form.data.items():
            if student_id == "csrf_token" or student_id == "teacher":
                continue

            if here == True:
                attendance_status = AttendanceType.HERE.value
            else:
                attendance_status = AttendanceType.ABSENT.value

            students.append(
                AttendanceStudentSchema(student_id=student_id, here=attendance_status)
            )

        lesson = await LessonsService.get_by_id(lesson_id, session)
        attendance_data = AttendanceCreateSchema(
            lesson_id=lesson.id,
            bonus=lesson.bonus,
            teacher_id=form.teacher.data,
            students=students,
        )

        await AttendanceService.make_attendance(attendance_data, session)
        set_flash_message(request, "Attendance recorded successfully.", "info")

    except Exception as e:
        set_flash_message(
            request, f"An error occurred while processing attendance: {e}", "error"
        )
        return RedirectResponse(
            url=request.url_for("attendance:get-attendance", lesson_id=lesson.id),
            status_code=303,
        )

    return RedirectResponse(
        url=request.url_for("group:group-detail", group_id=lesson.group_id),
        status_code=303,
    )


@attendance_router.get(
    "/update/late/{lesson_student_id}",
    response_class=HTMLResponse,
    name="attendance:late_lesson_student",
)
@require_login(roles=[UserTypes.TEACHER, UserTypes.MANAGER, UserTypes.ADMIN])
async def late_lesson_student_view(
    request: Request,
    session: SessionDependency,
    lesson_student_id: str,
    user: dict = None,
):
    try:
        lesson_student = await LessonStudentService.late_lesson_student(
            lesson_student_id, session
        )
        set_flash_message(request, "Student marked as late.", "success")
        return RedirectResponse(
            url=request.url_for(
                "group:group-detail", group_id=lesson_student.lesson.group_id
            ),
            status_code=303,
        )
    except Exception as e:
        set_flash_message(request, f"An error occurred: {e}", "error")
        return RedirectResponse(
            url=request.url_for("group:group-list"), status_code=303
        )


@attendance_router.api_route(
    "/update/{lesson_id}",
    methods=["GET", "POST"],
    response_class=HTMLResponse,
    name="attendance:update-attendance",
)
@require_login(roles=[UserTypes.TEACHER, UserTypes.MANAGER, UserTypes.ADMIN])
async def update_attendance_view(
    request: Request,
    session: SessionDependency,
    lesson_id: str,
    user: dict = Depends(get_current_user_jinja),
):

    lesson = await LessonsService.get_by_id(lesson_id, session)
    if not lesson:
        set_flash_message(request, "Lesson not found.", "error")
        return RedirectResponse(
            url=request.url_for("group:group-list"), status_code=303
        )

    group = await GroupService.get_by_id(lesson.group_id, session)

    form = await AttendanceForm.create(
        lesson.group_id,
        session,
        await request.form() if request.method == "POST" else None,
        lesson_id=lesson.id,
    )

    if request.method == "POST" and form.validate():
        try:
            students = []
            for student_id, here in form.data.items():
                if student_id == "csrf_token" or student_id == "teacher":
                    continue

                if here == True:
                    attendance_status = AttendanceType.HERE.value
                else:
                    attendance_status = AttendanceType.ABSENT.value

                students.append(
                    AttendanceStudentSchema(
                        student_id=student_id, here=attendance_status
                    )
                )

            attendance_data = AttendanceUpdateSchema(
                lesson_id=lesson.id,
                bonus=lesson.bonus,
                teacher_id=form.teacher.data,
                students=students,
            )

            await AttendanceService.update_attendance(attendance_data, session)
            set_flash_message(request, "Attendance updated successfully.", "success")

            return RedirectResponse(
                url=request.url_for("group:group-detail", group_id=lesson.group_id),
                status_code=303,
            )

        except Exception as e:
            set_flash_message(
                request, f"An error occurred while updating attendance: {e}", "error"
            )

    return templates.TemplateResponse(
        request=request,
        name="attendance/update_attendance.html",
        context={
            "request": request,
            "user": user,
            "form": form,
            "group": group,
            "lesson_id": lesson.id,
            "messages": get_flashed_messages(request),
        },
    )


@attendance_router.get(
    "/student/{student_id}/attendance",
    response_class=HTMLResponse,
    name="attendance:student-attendance",
)
@require_login(roles=[UserTypes.TEACHER, UserTypes.MANAGER, UserTypes.ADMIN, UserTypes.CEO])
async def student_attendance_view(
    request: Request,
    session: SessionDependency,
    student_id: str,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    user: dict = None,
):
    try:
        student = await StudentService.get_by_id(student_id, session)

        start_date = None if start_date == "" else start_date
        end_date = None if end_date == "" else end_date
    
        if start_date:
            start_date = datetime.strptime(start_date, "%Y-%m-%d").date()
        if end_date:
            end_date = datetime.strptime(end_date, "%Y-%m-%d").date()

        # Pass start_date and end_date to your service
        attendances = await AttendanceService.get_student_attendance_table(
            student_id, session, start_date, end_date
        )

        return templates.TemplateResponse(
            request=request,
            name="attendance/student_attendance.html",
            context={
                "request": request,
                "user": user,
                "attendance_table": attendances,
                "student": student,
                "messages": get_flashed_messages(request),
                "active_tab": "attendance",
                "start_date": start_date,
                "end_date": end_date,
            },
        )
    except Exception as e:
        set_flash_message(request, f"An error occurred: {e}", "error")
        return RedirectResponse(
            url=request.url_for("students:student-list"), status_code=303
        )
