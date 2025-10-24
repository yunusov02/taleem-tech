from datetime import timedelta, datetime
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm

from apps.dependencies import SessionDependency
from apps.settings import settings, jwt_settings
from apps.users.service import UserService
from apps.users.models import Users
from apps.users.schemas import UserReadSchema

from .schemas import Token, TokenData
from .utils import authenticate_user, create_access_token, get_current_active_user


router = APIRouter()


@router.post("/token")
async def login_for_access_token(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    session: SessionDependency,
) -> Token:

    username = form_data.username
    password = form_data.password

    auth_user = await authenticate_user(
        username=username, password=password, session=session
    )

    if not auth_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = await UserService.get_user_by_username(username, session)

    access_token_expires = timedelta(minutes=jwt_settings.ACCESS_TOKEN_EXPIRES_MINUTES)
    access_token = create_access_token(
        data={
            "username": user.username,
            "centre_id": str(user.centre_id),
            "role": user.title,
            "is_superuser": user.is_superuser,
        },
        expires_delta=access_token_expires,
    )

    return Token(access_token=access_token, token_type="bearer")


@router.get("/me", response_model=UserReadSchema)
async def me(
    current_user: Annotated[Users, Depends(get_current_active_user)],
) -> UserReadSchema | None:
    return current_user
