from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse

from src.apps.auth.utils import get_current_user_jinja
from src.apps.course.schemas import CourseCreateSchema, CourseUpdateSchema
from src.apps.course.service import CourseService
from src.core.dependencies import CommonParametersDependency, SessionDependency
from src.core.types import UserTypes
from src.frontend.forms.core import CourseCreateForm
from src.frontend.utils import (
    check_user,
    get_flashed_messages,
    require_login,
    set_flash_message,
)

from ..config import templates

course_router = APIRouter()


@course_router.get("/", response_class=HTMLResponse, name="course:course-list")
@require_login(roles=[UserTypes.MANAGER, UserTypes.CEO])
async def get_courses(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    user: dict = None,
):

    courses = await CourseService.get_course_by_centre_mixed(user["centre_id"], session)

    form = await CourseCreateForm.create(user["centre_id"], session)

    return templates.TemplateResponse(
        request=request,
        name="courses/course_list.html",
        context={
            "user": user,
            "courses": courses,
            "item": "Course",
            "form": form,
            "messages": get_flashed_messages(request),
        },
    )


@course_router.post("/create", response_class=HTMLResponse, name="course:course-create")
@require_login(roles=[UserTypes.MANAGER, UserTypes.CEO])
async def create_course(
    request: Request,
    session: SessionDependency,
    user: dict = Depends(get_current_user_jinja),
):

    if isinstance(user, RedirectResponse):
        return user

    form = await CourseCreateForm.create(
        user["centre_id"], session, None, formdata=await request.form()
    )

    print("\n\n", form.data)
    if form.validate():

        course_data = CourseCreateSchema.model_validate(
            {
                "name": form.name.data,
                "parent_id": form.parent.data if form.parent.data != "" else None,
                "centre_id": user["centre_id"],
            }
        )

        new_course = await CourseService.create(course_data, session)

        set_flash_message(request, "New Course created", "info")
    else:
        set_flash_message(request, "We can't validate course data", "error")

    return RedirectResponse(
        url=request.url_for("course:course-list"), status_code=status.HTTP_303_SEE_OTHER
    )


@course_router.get(
    "/delete/{course_id}", response_class=HTMLResponse, name="course:course-delete"
)
@require_login(roles=[UserTypes.MANAGER, UserTypes.CEO])
async def delete_course(
    request: Request, session: SessionDependency, course_id: str, user: dict = None
):
    try:
        room_to_delete = await CourseService.delete(course_id, session)

        if room_to_delete:
            set_flash_message(request, "Course successfully deleted", "success")
    except HTTPException as ex:
        set_flash_message(request, ex.detail, "error")

    return RedirectResponse(url=request.url_for("course:course-list"), status_code=303)


@course_router.api_route(
    "/edit/{course_id}",
    methods=["GET", "POST"],
    response_class=HTMLResponse,
    name="course:course-edit",
)
@require_login(roles=[UserTypes.MANAGER, UserTypes.CEO])
async def edit_course(
    request: Request,
    session: SessionDependency,
    course_id: str,
    user: dict = Depends(get_current_user_jinja),
):
    check_user(request, user, "home", [UserTypes.MANAGER])

    course = await CourseService.get_by_id(course_id, session)

    if not course:
        set_flash_message(request, "Course not Found", "error")
        return RedirectResponse(url=request.url_for("room:room-list"), status_code=303)

    if request.method == "GET":
        form = await CourseCreateForm.create(user["centre_id"], session, obj=course)
    else:
        form = await CourseCreateForm.create(
            user["centre_id"], session, None, formdata=await request.form()
        )

    if request.method == "POST" and form.validate():

        try:
            course_data = CourseUpdateSchema.model_validate(
                {
                    "name": form.name.data,
                    "parent_id": form.parent.data if form.parent.data != "" else None,
                }
            )

            course_to_update = await CourseService.update(
                course.id, course_data, session
            )
            set_flash_message(request, "Room updated Successfully", "success")
            return RedirectResponse(
                url=request.url_for("course:course-list"), status_code=303
            )
        except HTTPException as ex:
            set_flash_message(request, ex.detail, "error")

    return templates.TemplateResponse(
        request=request,
        name="courses/course_edit.html",
        context={
            "form": form,
            "user": user,
            "item": "Course",
            "course": course,
            "messages": get_flashed_messages(request),
        },
    )
