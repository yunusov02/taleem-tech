from fastapi import APIRouter

from .auth import auth as auth_router
from apps.frontend.students.views import students as students_router
from apps.frontend.groups.views import groups as group_router

views_router = APIRouter()



views_router.include_router(auth_router)
views_router.include_router(students_router)
views_router.include_router(group_router)


