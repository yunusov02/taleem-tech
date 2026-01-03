from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from src.core.types import UserTypes
from src.apps.auth.utils import get_current_user, get_current_user_jinja
from src.apps.group.studentgroup.schemas import (
    DiscountStudentGroupCreateSchema,
    DiscountStudentGroupReadSchema,
    DiscountStudentGroupUpdateSchema,
    StudentGroupCreateSchema,
    StudentGroupOnlyReadSchema,
)
from src.apps.group.studentgroup.service import (
    DiscountStudentGroupService,
    StudentGroupService,
)
from src.apps.payments.payment.service import PaymentService
from src.apps.student.schemas import (
    StudentDetailSchema,
    StudentInfoReadSchema,
    StudentReadSchema,
)
from src.apps.student.service import StudentService
from src.core.dependencies import CommonParametersDependency, SessionDependency
from src.frontend.forms.studentgroups import DiscountStudentGroupForm, StudentGroupForm
from src.frontend.forms.students import StudentCreateForm

from ..config import templates
from ..utils import get_flashed_messages, require_login, set_flash_message

studentgroup_router = APIRouter()


@studentgroup_router.get(
    "/groups/{student_id}",
    response_class=HTMLResponse,
    name="studentgroup:studentgroup",
)
@require_login(roles=[UserTypes.MANAGER, UserTypes.ADMIN, UserTypes.TEACHER])
async def student_groups(
    request: Request, session: SessionDependency, student_id: str, user: dict = None
):

    student = await StudentService.get_by_id(student_id, session)

    if student is None:
        return HTMLResponse(content="Student not found", status_code=404)

    student_data = StudentDetailSchema(
        **StudentReadSchema.model_dump(student),
        branch=student.branch,
        info=(
            StudentInfoReadSchema.model_dump(student.info)
            if student.info is not None
            else None
        ),
    )

    form = await StudentGroupForm.create(branch_id=student.branch_id, session=session)

    groups = await StudentGroupService.get_student_groups(
        student_id=student.id, session=session, commons=None
    )
    group_list = [StudentGroupOnlyReadSchema.model_validate(gr) for gr in groups]

    return templates.TemplateResponse(
        request=request,
        name="studentgroups/student_groups.html",
        context={
            "student": student_data.model_dump(),
            "groups": group_list,
            "user": user,
            "active_tab": "groups",
            "form": form,
            "item": "to Group",
            "messages": get_flashed_messages(request),
        },
    )


@studentgroup_router.post(
    "/create/{student_id}",
    response_class=HTMLResponse,
    name="studentgroup:studentgroup-create",
)
@require_login(roles=[UserTypes.MANAGER, UserTypes.ADMIN])
async def studentgroup_create(
    request: Request,
    session: SessionDependency,
    student_id: str,
    user: dict = Depends(get_current_user_jinja),
):

    if isinstance(user, RedirectResponse):
        return user

    if user.get("branch_id") is None:
        set_flash_message(request, "You can't add student to group", category="error")
        return RedirectResponse(
            request.url_for("studentgroup:studentgroup", student_id=student_id),
            status_code=303,
        )

    form = await StudentGroupForm.create(
        branch_id=user.get("branch_id"), session=session, formdata=await request.form()
    )

    if not form.validate():
        for error in form.errors.values():
            set_flash_message(request, error[0], category="error")
        return RedirectResponse(
            request.url_for("studentgroup:studentgroup", student_id=student_id),
            status_code=303,
        )

    try:
        studentgroup_data = StudentGroupCreateSchema(
            student_id=student_id,
            group_id=form.group.data,
            active=form.active.data,
            author_id=user.get("id"),
        )

        new_studentgroup = await StudentGroupService.create(studentgroup_data, session)
        set_flash_message(
            request, "Student added to group successfully", category="success"
        )
    except Exception as e:
        set_flash_message(request, f"{str(e)}", category="error")

    return RedirectResponse(
        request.url_for("studentgroup:studentgroup", student_id=student_id),
        status_code=303,
    )


@studentgroup_router.get(
    "/freeze/{studentgroup_id}",
    response_class=HTMLResponse,
    name="studentgroup:studentgroup-freeze",
)
@require_login(roles=[UserTypes.MANAGER, UserTypes.ADMIN])
async def studentgroup_freeze(
    request: Request,
    session: SessionDependency,
    studentgroup_id: str,
    user: dict = None,
):

    if isinstance(user, RedirectResponse):
        return user

    try:
        await StudentGroupService.freeze_studentgroup(studentgroup_id, session)
        set_flash_message(
            request, "Student group frozen successfully", category="success"
        )
    except Exception as e:
        set_flash_message(request, f"{str(e)}", category="error")

    studentgroup = await StudentGroupService.get_by_id(studentgroup_id, session)
    if studentgroup is None:
        return RedirectResponse(
            request.url_for("student:student-list"), status_code=303
        )

    return RedirectResponse(
        request.url_for(
            "studentgroup:studentgroup", student_id=studentgroup.student_id
        ),
        status_code=303,
    )


@studentgroup_router.post(
    "/delete/{studentgroup_id}",
    response_class=HTMLResponse,
    name="studentgroup:studentgroup-delete",
)
@require_login(roles=[UserTypes.MANAGER, UserTypes.ADMIN])
async def studentgroup_delete(
    request: Request,
    session: SessionDependency,
    studentgroup_id: str,
    user: dict = Depends(get_current_user_jinja),
):

    if isinstance(user, RedirectResponse):
        return user

    studentgroup = await StudentGroupService.get_by_id(studentgroup_id, session)
    if not studentgroup:
        set_flash_message(request, "Student Group not found", "error")
        return RedirectResponse(request.url_for("student:student-list"), 303)

    try:
        await StudentGroupService.delete(studentgroup_id, session)
        set_flash_message(request, "Student removed from group successfully", "success")
    except Exception as e:
        set_flash_message(request, f"{str(e)}", "error")

    return RedirectResponse(
        request.url_for(
            "studentgroup:studentgroup", student_id=studentgroup.student_id
        ),
        303,
    )


@studentgroup_router.api_route(
    "/discount/{studentgroup_id}",
    methods=["GET", "POST"],
    response_class=HTMLResponse,
    name="studentgroup:studentgroup-discount",
)
@require_login(roles=[UserTypes.MANAGER, UserTypes.ADMIN])
async def studentgroup_discount_create(
    request: Request,
    session: SessionDependency,
    studentgroup_id: str,
    user: dict = Depends(get_current_user_jinja),
):

    if isinstance(user, RedirectResponse):
        return user

    studentgroup = await StudentGroupService.get_by_id(studentgroup_id, session)
    if not studentgroup:
        set_flash_message(request, "Student Group not found", "error")
        return RedirectResponse(request.url_for("student:student-list"), 303)

    form = DiscountStudentGroupForm()

    if request.method == "GET":
        form = DiscountStudentGroupForm()
    else:
        form = DiscountStudentGroupForm(await request.form())

    if request.method == "POST" and form.validate():
        try:

            studentgroup_discount_data = (
                DiscountStudentGroupCreateSchema.model_validate(
                    {
                        "amount": form.amount.data,
                        "start_time": form.start_time.data,
                        "end_time": form.end_time.data,
                        "studentgroup_id": studentgroup.id,
                    }
                )
            )

            dis_studentgroup = await DiscountStudentGroupService.create(
                studentgroup_discount_data, session
            )
            set_flash_message(request, "Discount applied successfully", "success")
            return RedirectResponse(
                request.url_for(
                    "studentgroup:studentgroup", student_id=studentgroup.student_id
                ),
                303,
            )
        except Exception as e:
            set_flash_message(request, f"{str(e)}", "error")

    return templates.TemplateResponse(
        request=request,
        name="studentgroups/student_group_discount.html",
        context={
            "studentgroup": studentgroup,
            "form": form,
            "user": user,
            "student": studentgroup.student,
            "messages": get_flashed_messages(request),
        },
    )


@studentgroup_router.get(
    "/delete/{dis_sgroup_id}",
    response_class=HTMLResponse,
    name="studentgroup:studentgroup-discount-delete",
)
@require_login(roles=[UserTypes.MANAGER, UserTypes.ADMIN])
async def studentgroup_discount_delete(
    request: Request,
    session: SessionDependency,
    dis_sgroup_id: str,
    user: dict = Depends(get_current_user_jinja),
):

    if isinstance(user, RedirectResponse):
        return user

    discount_sgroup = await DiscountStudentGroupService.get_by_id(
        dis_sgroup_id, session
    )
    if not discount_sgroup:
        set_flash_message(request, "Discount not found", "error")
        return RedirectResponse(request.url_for("student:student-list"), 303)

    try:
        await DiscountStudentGroupService.delete(dis_sgroup_id, session)
        set_flash_message(request, "Discount deleted successfully", "success")
    except Exception as e:
        set_flash_message(request, f"{str(e)}", "error")

    return RedirectResponse(
        request.url_for(
            "studentgroup:studentgroup",
            student_id=discount_sgroup.studentgroup.student_id,
        ),
        303,
    )
