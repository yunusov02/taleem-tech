from typing import Annotated

from fastapi import Depends, HTTPException, Path, status

from src.apps.auth.utils import get_current_active_user
from src.apps.users.models import Users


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
