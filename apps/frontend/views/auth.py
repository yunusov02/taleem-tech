import asyncio
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse

from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.frontend.forms.auth import BranchSwitchForm
from apps.frontend.utils import get_flashed_messages, set_flash_message, set_flash_message
from apps.hr.service import BranchEmployeesService
from apps.users.schemas import UserReadSchema
from apps.users.service import UserService
from apps.auth.utils import create_access_token, get_current_user_jinja, verify_password
from apps.settings import jwt_settings

from ..config import templates

auth = APIRouter()

@auth.get("/login", response_class=HTMLResponse)
async def login_page(
    request: Request,
):
    user = await get_current_user_jinja(request)

    if isinstance(user, dict):
        return RedirectResponse(
            url=request.url_for("home"),
            status_code=status.HTTP_303_SEE_OTHER
        )

    return templates.TemplateResponse(
        request=request,
        name="auth/login.html",
    )

@auth.post("/login", response_class=HTMLResponse)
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
            data= user_data,
            expires_delta=timedelta(minutes=jwt_settings.ACCESS_TOKEN_EXPIRES_MINUTES)            
        )
        
        response = RedirectResponse(url=request.url_for("home"), status_code=status.HTTP_303_SEE_OTHER)
        
        # Delete old token if exists
        response.delete_cookie("access_token")
        
        # Set new token
        response.set_cookie(
            key="access_token", 
            value=token, 
            httponly=True, 
            secure=False, 
            max_age=60 * jwt_settings.ACCESS_TOKEN_EXPIRES_MINUTES, 
            expires=datetime.now(timezone.utc) + timedelta(hours=8)
        )

        return response

    message = "Incorrect password." if user else "User not found."

    return templates.TemplateResponse(
        request=request,
        name="auth/login.html",
        context={"message": message},
    )


@auth.get("/logout")
async def logout():
    response = RedirectResponse(url="/login", status_code=303)
    response.delete_cookie("access_token")
    return response


@auth.api_route('/switch-branch/', response_class=HTMLResponse, methods=["GET", "POST"], name="auth:switch-branch")
async def switch_branch(
    request: Request,
    session: SessionDependency,
    user: dict = Depends(get_current_user_jinja)
):
         
    form = await BranchSwitchForm.create(
        session=session,
        centre_id=user['centre_id'], 
        branch_id=user.get('branch_id'), 
        formdata=await request.form() if request.method == "POST" else None,
    )

    if request.method == "POST" and form.validate():

        user_data = {
            "id": user['id'],
            "username": user['username'],
            "title": user['title'],
            "centre_id": user['centre_id'],
            "branch_id": form.branch.data,
        }
        
        token = create_access_token(
            data= user_data,
            expires_delta=timedelta(minutes=jwt_settings.ACCESS_TOKEN_EXPIRES_MINUTES)            
        )

        response = RedirectResponse(url=request.url_for("user:user-profile"), status_code=status.HTTP_303_SEE_OTHER)
        
        # Delete old token if exists
        response.delete_cookie("access_token")
        
        # Set new token
        response.set_cookie(
            key="access_token", 
            value=token, 
            httponly=True, 
            secure=False, 
            max_age=60 * jwt_settings.ACCESS_TOKEN_EXPIRES_MINUTES, 
            expires=datetime.now(timezone.utc) + timedelta(hours=8)
        )

        set_flash_message(request, "Branch switched successfully.", "success")

        return response
    
    return templates.TemplateResponse(
        request=request,
        name="auth/switch_branch.html",
        context={
            "form": form,
            "user": user,
            "messages": get_flashed_messages(request)
            }
    )

