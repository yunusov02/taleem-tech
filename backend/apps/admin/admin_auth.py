import secrets

from sqladmin.authentication import AuthenticationBackend
from starlette.middleware import Middleware
from starlette.middleware.sessions import SessionMiddleware
from starlette.requests import Request

from apps.auth.security import create_token, decode_token
from apps.settings import jwt_settings, settings


class AdminAuth(AuthenticationBackend):
    async def login(self, request: Request) -> bool:
        form = await request.form()
        # Both are always compared, in constant time.
        username = secrets.compare_digest(
            str(form.get("username", "")).encode(), settings.ADMIN_USERNAME.encode()
        )
        password = secrets.compare_digest(
            str(form.get("password", "")).encode(), settings.ADMIN_PASSWORD.encode()
        )
        if not (username and password):
            return False
        request.session["token"] = create_token("admin", {})
        return True

    async def logout(self, request: Request) -> bool:
        request.session.clear()
        return True

    async def authenticate(self, request: Request) -> bool:
        token = request.session.get("token")
        return bool(token) and decode_token("admin", token) is not None


authentication_backend = AdminAuth(secret_key=jwt_settings.SECRET_KEY)
# By default the cookie would also be sent over plain HTTP.
authentication_backend.middlewares = [
    Middleware(
        SessionMiddleware,
        secret_key=jwt_settings.SECRET_KEY,
        https_only=settings.COOKIE_SECURE,
    )
]
