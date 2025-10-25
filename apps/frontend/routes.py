from fastapi import APIRouter

from .auth import auth as auth_router

views_router = APIRouter()



views_router.include_router(auth_router)

