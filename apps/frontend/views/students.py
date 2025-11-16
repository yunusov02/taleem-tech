from ast import List
from typing import Optional
from fastapi import APIRouter, Depends, Request, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi import Query

from apps.auth.utils import get_current_user_jinja
from apps.group.studentgroup.schemas import StudentGroupOnlyReadSchema
from apps.group.studentgroup.service import StudentGroupService
from apps.payments.payment.schemas import PaymentReadSchema
from apps.payments.payment.service import PaymentService
from apps.student.schemas import StudentCreateSchema, StudentDetailSchema, StudentInfoCreateSchema, StudentInfoReadSchema, StudentReadSchema
from apps.student.service import StudentInfoService, StudentService
from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.types import StudentType

from ..config import templates
from ..forms.students import StudentCreateForm
from ..utils import require_login, set_flash_message, get_flashed_messages

student_router = APIRouter()


@student_router.get("/studentlist", response_class=HTMLResponse, name="students:student-list")
@require_login
async def get_all_students(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    status: Optional[StudentType] = Query(None),
    user: dict = None,  # user will be injected by decorator
):
    
    if user.get('branch_id') is not None:
        students = await StudentService.get_students_by_branch(
            branch_id=user['branch_id'],
            session=session,
            commons=commons,
            status=status
        )
    else:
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
            "messages": get_flashed_messages(request),
            "students": students,
            "user": user,
            "item": "Student",
            "form": form
        }
    )


@student_router.post('/student/create', response_class=HTMLResponse, name="students:student-create")
async def create_student_view(
    request: Request,
    session: SessionDependency,
    user: dict = Depends(get_current_user_jinja)
):
    
    if isinstance(user, RedirectResponse):
        return user
    
    if user.get('branch_id') is None:
        set_flash_message(request, "You can't create students", category="error")
    
    form = StudentCreateForm(await request.form())

    if form.validate() and user.get('branch_id') is not None:

        student_data = StudentCreateSchema.model_validate({
            "first_name": form.first_name.data,
            "last_name": form.last_name.data,
            "phone_number": form.phone_number.data,
            "status": form.status.data,
            "branch_id": user['branch_id']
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


@student_router.get('/student/{student_id}', response_class=HTMLResponse, name="students:student-detail")
@require_login
async def student_detail(
    request: Request,
    session: SessionDependency,
    student_id: str,
    user: dict = None
):

    student = await StudentService.get_by_id(student_id, session)

    if student is None:
        return HTMLResponse(content="Student not found", status_code=404)

    student_data = StudentDetailSchema(
        **StudentReadSchema.model_dump(student),
        branch=student.branch,
        info=StudentInfoReadSchema.model_dump(student.info) if student.info is not None else None
    )

    payments = await PaymentService.get_payments_by_student(student_id=student.id, session=session, commons=None)
    payment_list = [PaymentReadSchema.model_validate(pay) for pay in payments]    

    groups = await StudentGroupService.get_student_groups(student_id=student.id, session=session, commons=None)
    group_list = [StudentGroupOnlyReadSchema.model_validate(gr) for gr in groups]

    return templates.TemplateResponse(
        request=request,
        name="students/student_detail.html",
        context = {
            "student": student_data.model_dump(),
            "payments": payment_list,
            "groups": group_list,
            "user": user
        }
    )

