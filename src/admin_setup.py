from fastapi import FastAPI
from sqladmin import Admin

from src.apps.admin.admin_auth import authentication_backend
from src.apps.admin.model_registers import CentreAdmin, UsersAdmin
from src.db.engine import engine


def register_admin_models(admin: Admin):
    admin.add_view(CentreAdmin)
    admin.add_view(UsersAdmin)


def admin_setup(app: FastAPI):

    admin = Admin(
        app=app,
        engine=engine,
        authentication_backend=authentication_backend,
    )

    register_admin_models(admin)
