from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi import Query

from apps.auth.utils import get_current_user_jinja
from apps.student.schemas import StudentDetailSchema, StudentInfoReadSchema, StudentReadSchema
from apps.student.service import StudentInfoService, StudentService
from apps.dependencies import SessionDependency, CommonParametersDependency

from ..config import templates

students = APIRouter()


@students.get("/studentlist", response_class=HTMLResponse, name="students:student-list")
async def get_all_students(
    request: Request,
    session: SessionDependency, 
    commons: CommonParametersDependency,
    user: str = Depends(get_current_user_jinja),
    status: str | None = Query('all')
):

    students = await StudentService.get_students_by_centre(
        centre=user['centre_id'],
        session=session,
        commons=commons,
        status=status
    )

    return templates.TemplateResponse(
        request=request,
        name="students/student_list.html",
        context= {
            "students": students,
            "user": user,
            "item": "Student"
        }
    )


@students.get('/student/{student_id}', response_class=HTMLResponse, name="students:student-detail") # delete student
async def student_detail(
    student_id: str,
    request: Request,
    session: SessionDependency,
    user: str = Depends(get_current_user_jinja)
):

    student = await StudentService.get_by_id(student_id, session)

    if student is None:
        return HTMLResponse(content="Student not found", status_code=404)

    student_data = StudentDetailSchema(
        **StudentReadSchema.model_dump(student),
        branch=student.branch,
        info=StudentInfoReadSchema.model_dump(student.info)
    )


    return templates.TemplateResponse(
        request=request,
        name="students/student_detail.html",
        context = {
            "student": student_data.model_dump(),
            "created_at": student.created_at,
            "user": user
        }
    )

