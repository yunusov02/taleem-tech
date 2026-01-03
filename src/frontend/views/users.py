from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse

from src.apps.auth.utils import get_current_user_jinja
from src.apps.branch.service import BranchService
from src.apps.finance.service import SalaryService
from src.apps.group.groups.service import GroupService
from src.apps.hr.service import BranchEmployeesService
from src.apps.users.schemas import UserCreateSchema
from src.apps.users.service import UserService
from src.core.dependencies import CommonParametersDependency, SessionDependency
from src.core.errors import ResourceNotFound
from src.core.types import UserTypes
from src.frontend.forms.users import UserCreateForm
from src.frontend.utils import get_flashed_messages, require_login, set_flash_message

from ..config import templates

users = APIRouter()


@users.get("/users", response_class=HTMLResponse, name="user:user-list")
@require_login(roles=[UserTypes.CEO])
async def get_all_users(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    title: Optional[UserTypes] = Query(None),
    user: dict = None,
):

    users_all = await UserService.get_users_by_centre(
        centre_id=user["centre_id"], session=session, commons=commons, title=title
    )

    form = UserCreateForm()

    return templates.TemplateResponse(
        request=request,
        name="users/user_list.html",
        context={
            "users": users_all,
            "user": user,
            "item": "User",
            "form": form,
            "messages": get_flashed_messages(request),
            "titles": [
                (ut.value, ut.name.replace("_", " ").title()) for ut in UserTypes
            ],
            "commons": commons,
        },
    )


@users.get("/user/{user_id}", response_class=HTMLResponse, name="user:user-detail")
@require_login(roles=[UserTypes.CEO, UserTypes.MANAGER, UserTypes.ADMIN])
async def get_user_detail(
    request: Request, session: SessionDependency, user_id: str, user: dict = None
):

    user_detail = await UserService.get_by_id(user_id, session)
    branch = await BranchEmployeesService.get_branch_employee_and_branch(
        employee_id=user_detail.id, branch_id=user.get("branch_id"), session=session
    )

    return templates.TemplateResponse(
        request=request,
        name="users/user_detail.html",
        context={
            "user": user,
            "user_detail": user_detail,
            "branch_name": branch.name if branch else "N/A",
            "messages": get_flashed_messages(request),
        },
    )


@users.post("/users/create", response_class=HTMLResponse, name="user:user-create")
@require_login(roles=[UserTypes.CEO])
async def create_user(
    request: Request,
    session: SessionDependency,
    user: dict = Depends(get_current_user_jinja),
):

    if isinstance(user, RedirectResponse):
        return user

    if user.get("title") != "ceo":
        set_flash_message(request, "You can't create a user", "error")
        return RedirectResponse(
            url=request.url_for("user:user-list"), status_code=status.HTTP_303_SEE_OTHER
        )

    form = UserCreateForm(await request.form())

    if form.title.data == UserTypes.CEO.value:
        set_flash_message(request, "Only allowed to be one CEO", "error")
        return RedirectResponse(
            url=request.url_for("user:user-list"), status_code=status.HTTP_303_SEE_OTHER
        )

    if form.validate():

        user_data = UserCreateSchema.model_validate(
            {
                "first_name": form.first_name.data,
                "last_name": form.last_name.data,
                "username": form.username.data,
                "password": "password",
                "email": form.email.data,
                "phone_number": form.phone_number.data,
                "title": form.title.data,
                "active": form.active.data,
                "centre_id": user["centre_id"],
            }
        )

        user = await UserService.create(user_data, session)

        set_flash_message(request, "User successfully created", "info")
        return RedirectResponse(
            url=request.url_for("user:user-detail", user_id=user.id),
            status_code=status.HTTP_303_SEE_OTHER,
        )

    else:
        set_flash_message(request, "Error for validation", "error")

    return RedirectResponse(
        url=request.url_for("user:user-list"), status_code=status.HTTP_303_SEE_OTHER
    )


@users.get("/user/{user_id}/edit", response_class=HTMLResponse, name="user:user-edit")
@require_login(roles=[UserTypes.CEO])
async def edit_user_view(
    request: Request, session: SessionDependency, user_id: str, user: dict = None
):
    user_detail = await UserService.get_by_id(user_id, session)

    form = UserCreateForm(obj=user_detail)

    return templates.TemplateResponse(
        request=request,
        name="users/user_edit.html",
        context={
            "user": user,
            "user_detail": user_detail,
            "form": form,
            "messages": get_flashed_messages(request),
        },
    )


@users.get(
    "/user/{user_id}/groups", response_class=HTMLResponse, name="user:user-groups"
)
@require_login(roles=[UserTypes.CEO, UserTypes.MANAGER, UserTypes.ADMIN])
async def get_user_groups(
    request: Request, session: SessionDependency, user_id: str, user: dict = None
):

    user_detail = await UserService.get_by_id(user_id, session)
    groups = await GroupService.get_groups_by_teacher(
        teacher_id=user_id, session=session, commons=None
    )

    return templates.TemplateResponse(
        request=request,
        name="users/user_groups.html",
        context={
            "user": user,
            "user_detail": user_detail,
            "groups": groups,
            "messages": get_flashed_messages(request),
        },
    )


@users.get(
    "/user/{user_id}/attendance",
    response_class=HTMLResponse,
    name="user:user-attendance",
)
@require_login(roles=[UserTypes.CEO, UserTypes.MANAGER, UserTypes.ADMIN])
async def get_user_attendance(
    request: Request, session: SessionDependency, user_id: str, user: dict = None
):

    user_detail = await UserService.get_by_id(user_id, session)

    return templates.TemplateResponse(
        request=request,
        name="users/user_attendance.html",
        context={
            "user": user,
            "user_detail": user_detail,
            "messages": get_flashed_messages(request),
        },
    )
