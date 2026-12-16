from typing import Annotated

from fastapi import Depends, HTTPException, status

from apps.auth.utils import get_current_active_user
from apps.types import UserTypes
from apps.users.models import Users

CurrentUserDependency = Annotated[Users, Depends(get_current_active_user)]


class RoleChecker:

    def __init__(self, *allowed_roles: UserTypes) -> None:
        self.allowed_roles = allowed_roles

    def __call__(self, current_user: CurrentUserDependency) -> Users:

        if current_user.title in self.allowed_roles:
            return current_user

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not allowed to perform this action",
        )


def allow(*roles: UserTypes):
    """Route-level role check: `dependencies=[allow(UserTypes.CEO)]`."""
    return Depends(RoleChecker(*roles))


# Fixed role groups. Stage 1 replaces them with permissions stored in the database.
CEO_ONLY = allow(UserTypes.CEO)
MANAGEMENT = allow(UserTypes.CEO, UserTypes.MANAGER)
OFFICE = allow(UserTypes.CEO, UserTypes.MANAGER, UserTypes.ADMIN)
OFFICE_AND_TEACHERS = allow(
    UserTypes.CEO, UserTypes.MANAGER, UserTypes.ADMIN, UserTypes.TEACHER
)
CASHIERS = allow(
    UserTypes.CEO, UserTypes.MANAGER, UserTypes.ADMIN, UserTypes.FINANCE
)
ACCOUNTING = allow(UserTypes.CEO, UserTypes.MANAGER, UserTypes.FINANCE)
PAYROLL = allow(UserTypes.CEO, UserTypes.FINANCE)
PAYROLL_READERS = allow(UserTypes.CEO, UserTypes.FINANCE, UserTypes.HR)
SALES = allow(
    UserTypes.CEO, UserTypes.MANAGER, UserTypes.ADMIN, UserTypes.MARKETING
)
STAFFING = allow(UserTypes.CEO, UserTypes.MANAGER, UserTypes.HR)
STAFF_READERS = allow(
    UserTypes.CEO, UserTypes.MANAGER, UserTypes.HR, UserTypes.FINANCE
)
ACCOUNTS = allow(UserTypes.CEO, UserTypes.HR)
ACCOUNT_READERS = allow(UserTypes.CEO, UserTypes.HR, UserTypes.FINANCE)
