from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from apps.auth.utils import get_current_user_jinja
from apps.student.schemas import StudentDetailSchema, StudentInfoReadSchema, StudentReadSchema
from apps.student.service import StudentInfoService, StudentService
from apps.dependencies import SessionDependency, CommonParametersDependency

from ..config import templates

students = APIRouter()


from wtforms import Form, BooleanField, StringField, validators

class RegisterForm(Form):
    username = StringField()


@students.get("/studentlist", response_class=HTMLResponse) # delete studentlist
async def get_all_students(
    request: Request,
    session: SessionDependency, 
    commons: CommonParametersDependency,
    user: str = Depends(get_current_user_jinja)
):

    student_data = await StudentService.get_all(session, commons)

    return templates.TemplateResponse(
        request=request,
        name="admins/students/list_student.html",
        context= {
            "students": student_data
        }
    )


@students.get('/student/{student_id}', response_class=HTMLResponse) # delete student
async def student_detail(
    student_id: str,
    request: Request,
    session: SessionDependency
):

    student = await StudentService.get_by_id(student_id, session)
    created_at = student.created_at
    studentinfo = await StudentInfoService.get_student_info(student.id, session)

    student = StudentDetailSchema(
        **StudentReadSchema.model_dump(student),
        branch=student.branch,
        info=StudentInfoReadSchema.model_dump(studentinfo) if studentinfo else None
    )

    return templates.TemplateResponse(
        request=request,
        name="admins/students/student_detail.html",
        context={
            "student": student,
            "created_at": created_at
        }
    )

