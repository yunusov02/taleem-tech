from fastapi import FastAPI
from apps.db.engine import engine
from sqladmin import Admin

from apps.admin.admin_auth import authentication_backend
from apps.admin.model_registers import (
    CentreAdmin,
    UsersAdmin,
)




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


