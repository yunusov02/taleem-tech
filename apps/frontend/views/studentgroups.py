from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from typing import Optional
from fastapi import Query
from apps.auth.utils import get_current_user, get_current_user_jinja, get_current_user_jinja
from apps.frontend.forms.students import StudentCreateForm
from apps.group.studentgroup.schemas import StudentGroupCreateSchema, StudentGroupOnlyReadSchema
from apps.student.schemas import StudentDetailSchema, StudentReadSchema, StudentInfoReadSchema
from apps.student.service import StudentService
from apps.payments.payment.service import PaymentService
from apps.group.studentgroup.service import StudentGroupService
from ..config import templates
from ..utils import require_login, get_flashed_messages, set_flash_message

from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.frontend.forms.student_groups import StudentGroupForm


studentgroup_router = APIRouter()


@studentgroup_router.get('/groups/{student_id}', response_class=HTMLResponse, name="studentgroup:studentgroup")
@require_login
async def student_groups(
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

    form = await StudentGroupForm.create(branch_id=student.branch_id, session=session)

    groups = await StudentGroupService.get_student_groups(student_id=student.id, session=session, commons=None)
    group_list = [StudentGroupOnlyReadSchema.model_validate(gr) for gr in groups]

    return templates.TemplateResponse(
        request=request,
        name="studentgroups/student_groups.html",
        context = {
            "student": student_data.model_dump(),
            "groups": group_list,
            "user": user,
            "active_tab": "groups",
            "form": form,
            "item": "to Group",
            "messages": get_flashed_messages(request)
        }
    )



@studentgroup_router.post("/create/{student_id}", response_class=HTMLResponse, name="studentgroup:studentgroup-create")
async def studentgroup_create(
    request: Request,
    session: SessionDependency,
    student_id: str,
    user: dict = Depends(get_current_user_jinja)
):
    
    if isinstance(user, RedirectResponse):
        return user
    
    if user.get('branch_id') is None:
        set_flash_message(request, "You can't add student to group", category="error")
        return RedirectResponse(
            request.url_for("studentgroup:studentgroup", student_id=student_id),
            status_code=303
        )
    
    form = await StudentGroupForm.create(
        branch_id=user.get('branch_id'), 
        session=session, 
        formdata=await request.form()
    )

    if not form.validate():
        for error in form.errors.values():
            set_flash_message(request, error[0], category="error")
        return RedirectResponse(
            request.url_for("studentgroup:studentgroup", student_id=student_id),
            status_code=303
        )
    
    try:
        studentgroup_data = StudentGroupCreateSchema(
            student_id=student_id,
            group_id=form.group.data,
            active=form.active.data,
            author_id=user.get('id')
        )

        new_studentgroup = await StudentGroupService.create(studentgroup_data, session)
        set_flash_message(request, "Student added to group successfully", category="success")
    except Exception as e:
        set_flash_message(request, f"{str(e)}", category="error")
    
    return RedirectResponse(
        request.url_for("studentgroup:studentgroup", student_id=student_id),
        status_code=303
    )


