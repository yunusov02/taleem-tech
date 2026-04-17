

from fastapi import Request


class AdminAuthService:

    @classmethod
    async def authenticate(cls, username: str, password: str) -> bool:
        if username == "admin" and password == "password":
            return True
        return False
    

    @classmethod
    async def login(cls, request: Request) -> bool:
        form = await request.form()
        username = form.get("username")
        password = form.get("password")

        is_authenticated = await cls.authenticate(username, password)
        if is_authenticated:
            request.session.update({"token": "..."})
            return True
        return False
    


    @classmethod
    async def logout(cls, request: Request) -> bool:
        request.session.clear()
        return True
    

    @classmethod
    async def is_authenticated(cls, request: Request) -> bool:
        token = request.session.get("token")
        if not token:
            return False
        return True
    

    



