import asyncio
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from httpx import request

from src.core.types import UserTypes
from src.apps.auth.utils import (
    create_access_token,
    get_current_user_jinja,
    verify_password,
)
from src.apps.hr.service import BranchEmployeesService
from src.apps.users.schemas import UserPasswordChangeSchema, UserReadSchema
from src.apps.users.service import UserService
from src.core.dependencies import CommonParametersDependency, SessionDependency
from src.core.settings import jwt_settings
from src.frontend.forms.auth import BranchSwitchForm, ChangePasswordForm
from src.frontend.utils import get_flashed_messages, set_flash_message, require_login

from ..config import templates

auth = APIRouter()


@auth.get("/login", response_class=HTMLResponse, name="auth:login")
async def login_page(
    request: Request,
):
    user = await get_current_user_jinja(request)

    if isinstance(user, dict):
        return RedirectResponse(
            url=request.url_for("home"), status_code=status.HTTP_303_SEE_OTHER
        )

    return templates.TemplateResponse(
        request=request,
        name="auth/login.html",
        context={"messages": get_flashed_messages(request)},
    )


@auth.post("/login", response_class=HTMLResponse, name="auth:login")
async def login_submit(request: Request, session: SessionDependency):

    message = ""

    form_data = await request.form()

    username = form_data.get("username")
    password = form_data.get("password")

    user = await UserService.get_user_by_username(username, session)
    br_em = await BranchEmployeesService.get_first_employee(user.id, session)

    if user and verify_password(password, user.password_hash):

        user_data = {
            "id": str(user.id),
            "username": user.username,
            "title": user.title,
            "centre_id": str(user.centre_id),
        }

        if br_em and br_em.branch_id is not None:
            user_data["branch_id"] = str(br_em.branch_id)

        token = create_access_token(
            data=user_data,
            expires_delta=timedelta(minutes=jwt_settings.ACCESS_TOKEN_EXPIRES_MINUTES),
        )

        response = RedirectResponse(
            url=request.url_for("home"), status_code=status.HTTP_303_SEE_OTHER
        )

        # Delete old token if exists
        response.delete_cookie("access_token")

        # Set new token
        response.set_cookie(
            key="access_token",
            value=token,
            httponly=True,
            secure=False,
            max_age=60 * jwt_settings.ACCESS_TOKEN_EXPIRES_MINUTES,
            expires=datetime.now(timezone.utc) + timedelta(hours=8),
        )

        return response

    message = "Incorrect password." if user else "User not found."

    return templates.TemplateResponse(
        request=request,
        name="auth/login.html",
        context={"message": message},
    )


@auth.get("/logout")
async def logout(request: Request):
    response = RedirectResponse(url=request.url_for("auth:login"), status_code=303)
    response.delete_cookie("access_token")
    return response


@auth.api_route(
    "/switch-branch/",
    response_class=HTMLResponse,
    methods=["GET", "POST"],
    name="auth:switch-branch",
)
@require_login()
async def switch_branch(
    request: Request,
    session: SessionDependency,
    user: dict = Depends(get_current_user_jinja),
):

    user_detail = await UserService.get_by_id(user["id"], session)

    form = await BranchSwitchForm.create(
        session=session,
        centre_id=user["centre_id"],
        branch_id=user.get("branch_id"),
        formdata=await request.form() if request.method == "POST" else None,
    )

    if request.method == "POST" and form.validate():

        user_data = {
            "id": user["id"],
            "username": user["username"],
            "title": user["title"],
            "centre_id": user["centre_id"],
            "branch_id": form.branch.data,
        }

        token = create_access_token(
            data=user_data,
            expires_delta=timedelta(minutes=jwt_settings.ACCESS_TOKEN_EXPIRES_MINUTES),
        )

        response = RedirectResponse(
            url=request.url_for("user:user-detail", user_id=user["id"]),
            status_code=status.HTTP_303_SEE_OTHER,
        )

        # Delete old token if exists
        response.delete_cookie("access_token")

        # Set new token
        response.set_cookie(
            key="access_token",
            value=token,
            httponly=True,
            secure=False,
            max_age=60 * jwt_settings.ACCESS_TOKEN_EXPIRES_MINUTES,
            expires=datetime.now(timezone.utc) + timedelta(hours=8),
        )

        set_flash_message(request, "Branch switched successfully.", "success")

        return response

    return templates.TemplateResponse(
        request=request,
        name="auth/switch_branch.html",
        context={
            "form": form,
            "user": user,
            "user_detail": user_detail,
            "messages": get_flashed_messages(request),
        },
    )


@auth.api_route(
    "/change-password/",
    response_class=HTMLResponse,
    methods=["GET", "POST"],
    name="auth:change-password",
)
@require_login()
async def change_password(
    request: Request,
    session: SessionDependency,
    user: dict = Depends(get_current_user_jinja),
):

    if isinstance(user, RedirectResponse):
        return user

    user_detail = await UserService.get_by_id(user["id"], session)

    if request.method == "GET":
        form = ChangePasswordForm()
    else:
        form = ChangePasswordForm(formdata=await request.form())

    if request.method == "POST" and form.validate():

        try:
            data = UserPasswordChangeSchema(
                id=user["id"],
                old_password=form.old_password.data,
                new_password=form.new_password.data,
            )
            user = await UserService.change_password(data, session)
            set_flash_message(request, "Password Changed successfully", "success")

            response = RedirectResponse(
                url=request.url_for("auth:login"), status_code=303
            )

            response.delete_cookie("access_token")

            return response

        except Exception as e:
            set_flash_message(request, f"{e}", "error")

        return RedirectResponse(
            url=request.url_for("auth:change-password"), status_code=303
        )

    return templates.TemplateResponse(
        request=request,
        name="auth/reset_password.html",
        context={
            "user": user,
            "form": form,
            "user_detail": user_detail,
            "messages": get_flashed_messages(request),
        },
    )


@auth.get("/forbidden", response_class=HTMLResponse, name="auth:forbidden")
async def forbidden_page(
    request: Request,
    session: SessionDependency,
    user: dict = Depends(get_current_user_jinja),
):
    return templates.TemplateResponse(
        request=request,
        name="auth/forbidden.html",
        context={
            "messages": get_flashed_messages(request),
            "user": user,
        },
    )