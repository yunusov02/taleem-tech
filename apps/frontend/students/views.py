from fastapi import APIRouter, Depends, Request, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi import Query

from apps.auth.utils import get_current_user_jinja
from apps.hr.service import BranchEmployeesService
from apps.student.schemas import StudentCreateSchema, StudentDetailSchema, StudentInfoCreateSchema, StudentInfoReadSchema, StudentReadSchema
from apps.student.service import StudentInfoService, StudentService
from apps.dependencies import SessionDependency, CommonParametersDependency

from ..config import templates
from .forms import StudentCreateForm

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

    form = StudentCreateForm()

    return templates.TemplateResponse(
        request=request,
        name="students/student_list.html",
        context= {
            "students": students,
            "user": user,
            "item": "Student",
            "form": form
        }
    )


@students.post('/student/create', response_class=HTMLResponse, name="students:student-create")
async def create_student_view(
    request: Request,
    session: SessionDependency,
    user: str = Depends(get_current_user_jinja)
):
    form = StudentCreateForm(await request.form())

    if form.validate():

        userbranch = await BranchEmployeesService.get_employee_by_user_id(
            user_id=user['id'],
            session=session
        )

        if userbranch is None:
            raise HTTPException(status_code=404, detail="Branch Employee Not found")

        student_data = StudentCreateSchema.model_validate({
            "first_name": form.first_name.data,
            "last_name": form.last_name.data,
            "phone_number": form.phone_number.data,
            "status": form.status.data,
            "branch_id": userbranch.branch_id
        })
        student = await StudentService.create(student_data, session)
        
        info = StudentInfoCreateSchema.model_validate({
            "address": form.address.data,
            "birthday": form.birthday.data,
            "gender": form.gender.data,
            "guardian_name": form.guardian_name.data,
            "guardian_phone": form.guardian_phone.data if form.guardian_phone.data else None,
            "notes": form.notes.data,
            "student": student,
            "student_id": student.id 
        })
        
        info = await StudentInfoService.create(info, session)
        
        return RedirectResponse(
            url=request.url_for("students:student-detail", student_id=student.id), 
            status_code=status.HTTP_303_SEE_OTHER
            )
    
    return RedirectResponse(
        url=request.url_for("students:student-list"), 
        status_code=status.HTTP_303_SEE_OTHER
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
        info=StudentInfoReadSchema.model_dump(student.info) if student.info is not None else None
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


@students.post('/student/{student_id}/update', response_class=HTMLResponse, name="students:student-update") # delete student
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
        info=StudentInfoReadSchema.model_dump(student.info) if student.info is not None else None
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

