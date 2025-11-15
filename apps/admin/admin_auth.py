from sqladmin import Admin
from sqladmin.authentication import AuthenticationBackend
from starlette.requests import Request
from starlette.responses import RedirectResponse

from apps.settings import settings, jwt_settings
from apps.auth.utils import create_access_token, decode_access_token

class AdminAuth(AuthenticationBackend):
    async def login(self, request: Request) -> bool:
        form = await request.form()

        username = form.get("username")
        password = form.get("password")

        if username != settings.ADMIN_USERNAME or password != settings.ADMIN_PASSWORD:
            return False
        
        token = create_access_token(data={"username": username})

        request.session.update({"token": token})

        return True


    async def logout(self, request: Request) -> bool:
        request.session.clear()
        return True


    async def authenticate(self, request: Request) -> bool:
        token = request.session.get("token")

        if not token:
            return False

        payload = decode_access_token(token)

        if not payload or payload.get("username") != settings.ADMIN_USERNAME:
            return False
        
        return True



authentication_backend = AdminAuth(secret_key=jwt_settings.SECRET_KEY)

