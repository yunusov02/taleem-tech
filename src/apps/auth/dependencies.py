from typing import Annotated, Any, List

from fastapi import Depends, HTTPException, status

from src.apps.auth.utils import get_current_active_user
from src.apps.users.models import Users
from src.core.types import UserTypes

CurrentUserDependency = Annotated[Users, Depends(get_current_active_user)]


class RoleChecker:

    def __init__(self, allowed_roles: List[str] | None) -> None:
        self.allowed_roles = list(UserTypes) if allowed_roles is None else allowed_roles

    def __call__(self, current_user: CurrentUserDependency) -> Any:

        if current_user.title in self.allowed_roles:
            return current_user

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not allowed to perform this action",
        )
