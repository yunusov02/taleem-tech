from fastapi.responses import RedirectResponse
from jose import JWTError
import jwt
import uuid
from jwt.exceptions import InvalidTokenError, ExpiredSignatureError
from fastapi import Depends, HTTPException, Path, Request, status
from typing import Annotated
from datetime import datetime, timedelta, timezone
from apps.settings import settings, jwt_settings, pwd_context, oauth2_scheme

from apps.dependencies import SessionDependency
from apps.users.schemas import UserReadSchema
from apps.users.service import UserService
from apps.users.models import Users


def get_password_hash(password: str) -> str:
    """Hash a plaintext password."""
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a hashed password."""
    return pwd_context.verify(plain_password, hashed_password)


async def authenticate_user(session: SessionDependency, username: str, password: str):
    user = await UserService.get_user_by_username(username, session)

    if user is None:
        return False

    if not verify_password(plain_password=password, hashed_password=user.password_hash):
        return False

    return True


def create_access_token(data: dict, expires_delta: timedelta | None = None):
    to_encode = data.copy()

    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=15)

    to_encode.update({"exp": expire})

    encoded_jwt = jwt.encode(
        to_encode, jwt_settings.SECRET_KEY, algorithm=jwt_settings.ALGORITHM
    )

    return encoded_jwt

def decode_access_token(token: str):
    try:
        return jwt.decode(token, jwt_settings.SECRET_KEY, algorithms=[jwt_settings.ALGORITHM])
    except JWTError:
        return None


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)], session: SessionDependency
):
    creditional_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate creditionals",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = jwt.decode(
            token, jwt_settings.SECRET_KEY, algorithms=[jwt_settings.ALGORITHM]
        )

        username = payload.get("username")

    except InvalidTokenError:
        raise creditional_exception

    user = await UserService.get_user_by_username(username, session)

    if user is None:
        raise creditional_exception

    return user


async def get_current_active_user(
    current_user: Annotated[Users, Depends(get_current_user)],
) -> Users | None:
    if not current_user.is_active:

        raise HTTPException(status_code=400, detail="Inactive user")

    return current_user


async def verify_centre(
    centre_id: Annotated[str, Path(...)],
    current_user: Annotated[Users, Depends(get_current_active_user)],
):
    if str(current_user.centre_id) != centre_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not allowed to access another centre",
        )

    return centre_id



async def get_current_user_jinja(request: Request):
    token = request.cookies.get("access_token")

    if not token:
        # No token at all → redirect to login
        return RedirectResponse(url="/login", status_code=303)

    try:
        payload: dict = decode_access_token(token)

    except ExpiredSignatureError:
        # Token expired → redirect + delete cookie
        response = RedirectResponse(url="/login?expired=1", status_code=303)
        response.delete_cookie("access_token")
        return response

    except JWTError:
        # Invalid or corrupted token
        response = RedirectResponse(url="/login", status_code=303)
        response.delete_cookie("access_token")
        return response

    # Build user data
    user_data = {
        "id": payload.get("id"),
        "username": payload.get("username"),
        "title": payload.get("title"),
        "centre_id": payload.get("centre_id"),
        "branch_id": payload.get("branch_id"),
    }

    if not user_data["username"]:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    return user_data
