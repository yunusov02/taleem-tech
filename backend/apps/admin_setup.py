from fastapi import FastAPI
from sqladmin import Admin

from apps.admin.admin_auth import authentication_backend
from apps.admin.model_registers import CentreAdmin, UserAdmin
from apps.db.session import engine


def admin_setup(app: FastAPI) -> None:
    """Pages of the platform owner at /admin. They see every centre."""
    admin = Admin(app=app, engine=engine, authentication_backend=authentication_backend)
    admin.add_view(CentreAdmin)
    admin.add_view(UserAdmin)
