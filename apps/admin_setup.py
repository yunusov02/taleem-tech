from fastapi import FastAPI

from sqladmin import Admin
from apps.admin.model_registers import register_admin_models

from apps.db.engine import engine



def admin_setup(app: FastAPI):
    admin = Admin(
        app=app,
        engine=engine
    )

    register_admin_models(admin)

