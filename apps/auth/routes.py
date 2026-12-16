from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm

from apps.dependencies import OAuth2PasswordBearerDependency, SessionDependency
from apps.settings import jwt_settings
from apps.users.schemas import UserReadSchema

from .dependencies import CurrentUserDependency
from .schemas import Token
from .utils import (
    authenticate_user,
    create_access_token,
    get_current_active_user,
    revoke_access_token,
)

# Works without a token. Everything else in the API requires one (apps/routes.py).
public_router = APIRouter()
router = APIRouter()


@public_router.post("/token")
async def login_for_access_token(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    session: SessionDependency,
) -> Token:

    user = await authenticate_user(
        username=form_data.username, password=form_data.password, session=session
    )

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(
        data={
            "username": user.username,
            "centre_id": str(user.centre_id),
            "role": user.title,
        },
        expires_delta=timedelta(minutes=jwt_settings.ACCESS_TOKEN_EXPIRES_MINUTES),
    )

    return Token(access_token=access_token, token_type="bearer")


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(get_current_active_user)],
)
async def logout(token: OAuth2PasswordBearerDependency) -> None:
    """Revoke this token. Other sessions of the same user stay open."""
    await revoke_access_token(token)


@router.get("/me", response_model=UserReadSchema)
async def me(current_user: CurrentUserDependency):
    return current_user
