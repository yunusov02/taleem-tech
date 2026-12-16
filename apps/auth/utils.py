import uuid
from datetime import datetime, timedelta, timezone
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from jwt.exceptions import InvalidTokenError

from apps.db.redis import RedisError, is_token_revoked, revoke_token
from apps.dependencies import OAuth2PasswordBearerDependency, SessionDependency
from apps.settings import jwt_settings, pwd_context
from apps.users.models import Users
from apps.users.service import UserService


def get_password_hash(password: str) -> str:
    """Hash a plaintext password."""
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a hashed password."""
    return pwd_context.verify(plain_password, hashed_password)


async def authenticate_user(
    session: SessionDependency, username: str, password: str
) -> Users | None:
    """The user, or None if the credentials are wrong or the account is disabled."""
    user = await UserService.get_user_by_username(username, session)

    if user is None or not user.is_active:
        return None

    if not verify_password(password, user.password_hash):
        return None

    return user


def create_access_token(data: dict, expires_delta: timedelta = timedelta(minutes=15)):
    payload = {
        **data,
        "jti": str(uuid.uuid4()),  # lets a single session be revoked on logout
        "exp": datetime.now(timezone.utc) + expires_delta,
    }
    return jwt.encode(
        payload, jwt_settings.SECRET_KEY, algorithm=jwt_settings.ALGORITHM
    )


def decode_access_token(token: str) -> dict | None:
    """The payload, or None if the token is malformed, tampered with or expired."""
    try:
        return jwt.decode(
            token,
            jwt_settings.SECRET_KEY,
            algorithms=[jwt_settings.ALGORITHM],
            options={"require": ["exp", "jti"]},
        )
    except InvalidTokenError:
        return None


async def read_access_token(token: str) -> dict | None:
    """Like decode_access_token, but also None for a token that was logged out."""
    payload = decode_access_token(token)
    if payload is None:
        return None

    try:
        revoked = await is_token_revoked(payload["jti"])
    except RedisError as error:
        # Without the store a logged-out token would be accepted again.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Session store is unavailable",
        ) from error

    return None if revoked else payload


async def revoke_access_token(token: str) -> None:
    payload = decode_access_token(token)
    if payload is not None:
        await revoke_token(payload["jti"], payload["exp"])


async def get_current_user(
    token: OAuth2PasswordBearerDependency, session: SessionDependency
) -> Users:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    payload = await read_access_token(token)
    if payload is None or not payload.get("username"):
        raise credentials_exception

    user = await UserService.get_user_by_username(payload["username"], session)
    if user is None:
        raise credentials_exception

    return user


async def get_current_active_user(
    current_user: Annotated[Users, Depends(get_current_user)],
) -> Users:
    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Inactive user"
        )

    return current_user


async def get_current_user_jinja(request: Request):
    """Session of the server-rendered pages. Removed together with them in stage 1."""
    token = request.cookies.get("access_token")
    if not token:
        return RedirectResponse(url="/login", status_code=303)

    payload = await read_access_token(token)
    if payload is None or not payload.get("username"):
        response = RedirectResponse(url="/login", status_code=303)
        response.delete_cookie("access_token")
        return response

    return {
        key: payload.get(key)
        for key in ("id", "username", "title", "centre_id", "branch_id")
    }
