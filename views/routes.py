from fastapi import APIRouter

from .students import students



views_router = APIRouter()


views_router.include_router(students, prefix="/students", tags=['students'])


