from typing import Annotated

from fastapi import Depends, HTTPException, Path, status

from src.apps.auth.utils import get_current_active_user
from src.apps.branch.service import BranchService
from src.apps.users.models import Users
from src.core.dependencies import SessionDependency


async def verify_branch(
    branch_id: Annotated[str, Path()],
    current_user: Annotated[Users, Depends(get_current_active_user)],
    session: SessionDependency,
):

    branch = await BranchService.get_by_id(branch_id, session)

    if not branch:
        raise HTTPException(404, "Branch Not Found")

    if str(branch.centre_id) != str(current_user.centre_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not allowed to access another service",
        )

    return branch_id
