"""How the browser stays logged in.

The token is in a cookie that JavaScript cannot read, so a script that gets into the
page cannot carry it away. A cookie is sent by the browser itself, also when another
site makes the request; that is why every change must repeat the CSRF token, which only
our own page can get (`GET /auth/me`).

Other clients (Swagger, scripts, the bot) send the token in the Authorization header.
"""

import hashlib
import hmac
import secrets
from datetime import timedelta
from typing import Annotated

from fastapi import Depends, Request, Response

from apps.errors import ApiError, ErrorCode
from apps.settings import jwt_settings, oauth2_scheme, settings

LIFETIME = timedelta(days=14)
COOKIE = "tizm_session"
CSRF_HEADER = "X-CSRF-Token"
_READING = {"GET", "HEAD", "OPTIONS"}


def csrf_token(token: str) -> str:
    """Belongs to one session and is of no use in another."""
    key = jwt_settings.SECRET_KEY.encode()
    return hmac.new(key, b"csrf:" + token.encode(), hashlib.sha256).hexdigest()


def get_token(
    request: Request, bearer: Annotated[str | None, Depends(oauth2_scheme)]
) -> str:
    if bearer:
        return bearer
    token = request.cookies.get(COOKIE)
    if not token:
        raise ApiError(ErrorCode.UNAUTHORIZED, headers={"WWW-Authenticate": "Bearer"})
    if request.method not in _READING:
        sent = request.headers.get(CSRF_HEADER, "")
        if not secrets.compare_digest(sent.encode(), csrf_token(token).encode()):
            raise ApiError(ErrorCode.CSRF)
    return token


TokenDependency = Annotated[str, Depends(get_token)]


def set_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(LIFETIME.total_seconds()),
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="strict",
    )


def clear_cookie(response: Response) -> None:
    response.delete_cookie(
        COOKIE, httponly=True, secure=settings.COOKIE_SECURE, samesite="strict"
    )
