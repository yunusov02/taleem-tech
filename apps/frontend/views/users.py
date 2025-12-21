from typing import Optional
from fastapi import APIRouter, Depends, Request, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi import Query

from apps.auth.utils import get_current_user_jinja
from apps.branch.service import BranchService
from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.errors import ResourceNotFound
from apps.frontend.forms.users import UserCreateForm
from apps.frontend.utils import get_flashed_messages, require_login, set_flash_message
from apps.types import UserTypes
from apps.users.schemas import UserCreateSchema
from apps.users.service import UserService

from ..config import templates

users = APIRouter()


@users.get('/users', response_class=HTMLResponse, name="user:user-list")
@require_login
async def get_all_users(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    title: Optional[UserTypes] = Query(None),
    user: dict = None
): 
    
    users_all = await UserService.get_users_by_centre(
        centre_id=user['centre_id'],
        session=session,
        commons=commons,
        title=title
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
            "titles": [(ut.value, ut.name.replace("_", " ").title()) for ut in UserTypes]
        }
    )


@users.get("/user/profile", response_class=HTMLResponse, name="user:user-profile")
@require_login
async def get_user_profile(
    request: Request,
    session: SessionDependency,
    user: dict = None
):
    
    if user['title'] == UserTypes.CEO.value:
        set_flash_message(request, "CEOs don't have profile pages.", "info")
        return RedirectResponse(
            url=request.url_for("user:user-list"),
            status_code=status.HTTP_303_SEE_OTHER
        )

    user_detail = await UserService.get_by_id(user['id'], session)
    branch = await BranchService.get_by_id(user['branch_id'], session)

    return templates.TemplateResponse(
        request=request,
        name="users/user_detail.html",
        context={
            "user": user,
            "user_detail": user_detail,
            "branch_name": branch.name if branch else "N/A",
            "messages": get_flashed_messages(request)
        }
    )


@users.get("/user/{user_id}", response_class=HTMLResponse, name="user:user-detail")
@require_login
async def get_user_detail(
    request: Request,
    session: SessionDependency,
    user_id: str,
    user: dict = None
): 

    user_detail = await UserService.get_by_id(user_id, session)
    branch = await BranchService.get_by_id(user['branch_id'], session)

    return templates.TemplateResponse(
        request=request,
        name="users/user_detail.html",
        context={
            "user": user,
            "user_detail": user_detail,
            "branch_name": branch.name if branch else "N/A",
            "messages": get_flashed_messages(request)
        }
    )



@users.post("/users/create", response_class=HTMLResponse, name="user:user-create")
async def create_user(
    request: Request,
    session: SessionDependency,
    user: dict = Depends(get_current_user_jinja)
):
    
    if isinstance(user, RedirectResponse):
        return user

    if user.get('title') != 'ceo':
        set_flash_message(request, "You can't create a user", "error")
        return RedirectResponse(url=request.url_for('user:user-list'), 
                                status_code=status.HTTP_303_SEE_OTHER)
    
    form = UserCreateForm(await request.form())

    if form.title.data == UserTypes.CEO.value:
        set_flash_message(request, "Only allowed to be one CEO", "error")
        return RedirectResponse(url=request.url_for('user:user-list'),
                                status_code=status.HTTP_303_SEE_OTHER)
    
    if form.validate():

        user_data = UserCreateSchema.model_validate({
                "first_name": form.first_name.data,
                "last_name": form.last_name.data,
                "username": form.username.data,
                "password": "password",
                "email": form.email.data,
                "phone_number": form.phone_number.data,
                "title": form.title.data,
                "active": form.active.data,
                "centre_id": user['centre_id']
        })

        user = await UserService.create(user_data, session)

        set_flash_message(request, "User successfully created", "info")
        return RedirectResponse(
            url=request.url_for("user:user-detail", user_id=user.id),
            status_code=status.HTTP_303_SEE_OTHER
        )
    
    else:
        set_flash_message(request, "Error for validation", "error")

    return RedirectResponse(
        url=request.url_for("user:user-list"),
        status_code=status.HTTP_303_SEE_OTHER
    )





