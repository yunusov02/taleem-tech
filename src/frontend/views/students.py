from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError

from src.apps.auth.utils import get_current_user_jinja
from src.apps.group.studentgroup.schemas import StudentGroupOnlyReadSchema
from src.apps.group.studentgroup.service import StudentGroupService
from src.apps.payments.payment.schemas import PaymentReadSchema
from src.apps.payments.payment.service import PaymentService
from src.apps.student.schemas import (
    StudentCreateSchema,
    StudentDetailSchema,
    StudentInfoCreateSchema,
    StudentInfoReadSchema,
    StudentInfoUpdateSchema,
    StudentReadSchema,
    StudentUpdateSchema,
)
from src.apps.student.service import StudentInfoService, StudentService
from src.core.dependencies import CommonParametersDependency, SessionDependency
from src.core.types import StudentType, UserTypes

from ..config import templates
from ..forms.students import StudentCreateForm
from ..utils import check_user, get_flashed_messages, require_login, set_flash_message

student_router = APIRouter()


@student_router.get("/", response_class=HTMLResponse, name="students:student-list")
@require_login()
async def get_all_students(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    status: Optional[StudentType] = Query(None),
    user: dict = None,  # user will be injected by decorator
):

    if user.get("branch_id") is not None:
        students = await StudentService.get_students_by_branch(
            branch_id=user["branch_id"], session=session, commons=commons, status=status
        )
    else:
        students = await StudentService.get_students_by_centre(
            centre_id=user["centre_id"], session=session, commons=commons, status=status
        )

    form = StudentCreateForm()

    return templates.TemplateResponse(
        request=request,
        name="students/student_list.html",
        context={
            "messages": get_flashed_messages(request),
            "students": students,
            "count": 234,  # get from redis
            "user": user,
            "item": "Student",
            "form": form,
            "student_statuses": [
                (st.value, st.name.replace("_", " ").title()) for st in StudentType
            ],
            "commons": commons,
        },
    )


@student_router.post(
    "/create", response_class=HTMLResponse, name="students:student-create"
)
@require_login(roles=[UserTypes.MANAGER, UserTypes.ADMIN])
async def create_student_view(
    request: Request,
    session: SessionDependency,
    user: dict = Depends(get_current_user_jinja),
):

    if isinstance(user, RedirectResponse):
        return user

    if user.get("branch_id") is None:
        set_flash_message(request, "You can't create students", category="error")

    form = StudentCreateForm(await request.form())

    if form.validate() and user.get("branch_id") is not None:
        try:

            student_data = StudentCreateSchema.model_validate(
                {
                    "first_name": form.first_name.data,
                    "last_name": form.last_name.data,
                    "phone_number": form.phone_number.data,
                    "status": form.status.data,
                    "branch_id": user["branch_id"],
                }
            )
            student = await StudentService.create(student_data, session)

            info = StudentInfoCreateSchema.model_validate(
                {
                    "address": form.address.data,
                    "birthday": form.birthday.data,
                    "gender": form.gender.data,
                    "guardian_name": form.guardian_name.data,
                    "guardian_phone": (
                        form.guardian_phone.data if form.guardian_phone.data else None
                    ),
                    "notes": form.notes.data,
                    "student": student,
                    "student_id": student.id,
                }
            )

            info = await StudentInfoService.create(info, session)

            return RedirectResponse(
                url=request.url_for("students:student-detail", student_id=student.id),
                status_code=status.HTTP_303_SEE_OTHER,
            )
        except HTTPException as ex:
            set_flash_message(request, ex.detail, "error")
        except ValidationError as ve:
            set_flash_message(request, "We can't validate phone number", "error")

    return RedirectResponse(
        url=request.url_for("students:student-list"),
        status_code=status.HTTP_303_SEE_OTHER,
    )


@student_router.get(
    "/{student_id}", response_class=HTMLResponse, name="students:student-detail"
)
@require_login()
async def student_detail(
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
        )
    )

    return templates.TemplateResponse(
        request=request,
        name="students/student_detail.html",
        context={
            "student": student_data.model_dump(),
            "user": user,
            "messages": get_flashed_messages(request),
        },
    )


@student_router.api_route(
    "/edit/{student_id}", methods=["GET", "POST"], name="students:student-edit"
)
@require_login(roles=[UserTypes.ADMIN, UserTypes.MANAGER])
async def edit_student(
    request: Request,
    session: SessionDependency,
    student_id: str,
    user: dict = Depends(get_current_user_jinja),
):

    student = await StudentService.get_by_id(student_id, session)

    if not student:
        set_flash_message(request, "Student Not found", "error")
        return RedirectResponse(request.url_for("students:student-list"), 303)

    form = StudentCreateForm()

    if request.method == "GET":
        data = {**student.__dict__, **student.info.__dict__}
        form = StudentCreateForm(data=data)
    else:
        form = StudentCreateForm(await request.form())

    if request.method == "POST" and form.validate():
        try:
            student_update = StudentUpdateSchema.model_validate(
                {
                    "first_name": form.first_name.data,
                    "last_name": form.last_name.data,
                    "phone_number": form.phone_number.data,
                    "status": form.status.data,
                    "branch_id": student.branch_id,
                }
            )

            student = await StudentService.update(student.id, student_update, session)

            info_data = {
                "address": form.address.data or None,
                "birthday": form.birthday.data or None,
                "gender": form.gender.data or None,
                "guardian_name": form.guardian_name.data or None,
                "guardian_phone": form.guardian_phone.data or None,
                "notes": form.notes.data or None,
            }

            student_info = await StudentInfoService.get_student_info(
                student_id, session
            )

            if student_info:
                info_update = StudentInfoUpdateSchema.model_validate(info_data)
                student_info = await StudentInfoService.update(
                    student_info.id, info_update, session
                )

            else:
                info_data["student_id"] = student.id
                info_create = StudentInfoCreateSchema.model_validate(info_data)
                student_info = await StudentInfoService.create(info_create, session)

            set_flash_message(request, "The Student successfully updated", "success")
            return RedirectResponse(
                request.url_for("students:student-detail", student_id=student_id), 303
            )

        except HTTPException as ex:
            set_flash_message(request, ex.detail, "error")
        except ValidationError as ve:
            set_flash_message(request, "We can't validate phone number", "error")

        return RedirectResponse(
            request.url_for("students:student-edit", student_id=student_id), 303
        )

    return templates.TemplateResponse(
        request=request,
        name="students/student_edit.html",
        context={
            "form": form,
            "user": user,
            "item": "Student",
            "student": student,
            "messages": get_flashed_messages(request),
        },
    )


@student_router.get(
    "/delete/{student_id}", response_class=HTMLResponse, name="students:student-delete"
)
@require_login(roles=[UserTypes.MANAGER, UserTypes.ADMIN])
async def delete_student(
    request: Request, session: SessionDependency, student_id: str, user: dict = None
):

    try:
        student_to_delete = await StudentService.delete(student_id, session)

        if student_to_delete:
            set_flash_message(request, "Student Deleted", "success")
    except HTTPException as ex:
        set_flash_message(request, ex.detail, "error")

    return RedirectResponse(
        url=request.url_for("students:student-list"),
        status_code=status.HTTP_303_SEE_OTHER,
    )
