from typing import Annotated

from fastapi import Depends, HTTPException, Path, status

from src.apps.auth.utils import get_current_active_user
from src.apps.course.service import CourseService
from src.apps.users.models import Users
from src.core.dependencies import SessionDependency


async def verify_course(
    course_id: Annotated[str, Path()],
    current_user: Annotated[Users, Depends(get_current_active_user)],
    session: SessionDependency,
):

    course = await CourseService.get_by_id(course_id, session)

    if not course:
        raise HTTPException(404, "Course Not Found")

    if str(course.centre_id) != str(current_user.centre_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not allowed to access another service",
        )

    return course
