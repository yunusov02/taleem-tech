from functools import wraps

from fastapi import Depends, Request, status
from fastapi.responses import RedirectResponse

from src.apps.auth.utils import get_current_user_jinja
from src.core.dependencies import SessionDependency
from src.core.types import UserTypes


def require_login(roles: list | None = None):
    def decorator(view_func):
        @wraps(view_func)
        async def wrapper(request: Request, *args, **kwargs):
            user = await get_current_user_jinja(request)

            # Not logged in
            if isinstance(user, RedirectResponse):
                return user

            # Role check
            if roles is not None:
                
                for role in roles:
                    print(role, user.get("title"), role == user.get("title"))

                if user.get("title") not in roles:
                    return RedirectResponse(
                        url=request.url_for("auth:forbidden"),
                        status_code=303,
                    )
                
            kwargs["user"] = user
            return await view_func(request, *args, **kwargs)

        return wrapper
    return decorator


def set_flash_message(request: Request, message: str, category: str = "info"):
    """
    Store a message in the session remporarily
    """

    if "flash_messages" not in request.session:
        request.session["flash_messages"] = []

    request.session["flash_messages"].append({"message": message, "category": category})


def get_flashed_messages(request: Request):
    """
    Retrieve and clear flash messages from the session
    """

    messages = request.session.pop("flash_messages", [])
    return messages


def check_user(
    request: Request,
    user: dict | RedirectResponse,
    redirect_url: str,
    allowed_users: list[UserTypes],
):

    if isinstance(user, RedirectResponse):
        return user

    if user.get("title") not in allowed_users:
        set_flash_message(request, "You are not allowed", "error")

        return RedirectResponse(
            url=request.url_for(redirect_url), status_code=status.HTTP_303_SEE_OTHER
        )
