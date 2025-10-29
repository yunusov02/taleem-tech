from datetime import timedelta
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.users.schemas import UserReadSchema
from apps.users.service import UserService
from apps.auth.utils import create_access_token, verify_password
from .config import templates


auth = APIRouter()

@auth.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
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

    if user and verify_password(password, user.password_hash):

        user_data = UserReadSchema.model_validate(user.model_dump()).model_dump(mode="json")

        token = create_access_token(
            data= user_data,
            expires_delta=timedelta(minutes=60 * 8)            
        )

        response = RedirectResponse(url="/home", status_code=303)
        response.set_cookie("access_token", token, httponly=True, secure=False)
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
