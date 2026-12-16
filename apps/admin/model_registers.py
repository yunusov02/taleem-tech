from datetime import datetime, timezone
from typing import Any

from pydantic import ValidationError
from sqladmin import ModelView
from starlette.requests import Request
from wtforms import Form, PasswordField, StringField
from wtforms.validators import InputRequired

from apps.auth.security import hash_password
from apps.centre.models import Centre
from apps.centre.schemas import CentreInput, Owner
from apps.centre.service import create_centre
from apps.db.session import AsyncSessionLocal
from apps.users.models import User

OWNER_FIELDS = {
    "owner_first_name": StringField("Director: first name", [InputRequired()]),
    "owner_last_name": StringField("Director: last name", [InputRequired()]),
    "owner_phone_number": StringField("Director: phone", [InputRequired()]),
    "owner_username": StringField("Director: username (optional)"),
    "owner_password": PasswordField("Director: password", [InputRequired()]),
}


def _readable(error: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors()
    )


class CentreAdmin(ModelView, model=Centre):
    """A new centre is created together with its director, roles and settings."""

    name = "Centre"
    name_plural = "Centres"
    icon = "fa-solid fa-building"
    can_delete = False  # make it inactive instead

    column_list = [Centre.name, Centre.phone, Centre.is_active, Centre.created_at]
    column_searchable_list = [Centre.name, Centre.phone]
    form_columns = [Centre.name, Centre.phone, Centre.description, Centre.is_active]
    form_create_rules = ["name", "phone", "description", *OWNER_FIELDS]
    form_edit_rules = ["name", "phone", "description", "is_active"]

    async def scaffold_form(self, rules: list[str] | None = None) -> type[Form]:
        form = await super().scaffold_form()
        if rules and "owner_phone_number" in rules:
            form = type("NewCentreForm", (form,), dict(OWNER_FIELDS))
        return form

    async def insert_model(self, request: Request, data: dict) -> Any:
        owner = {
            key.removeprefix("owner_"): data[key] for key in OWNER_FIELDS if data[key]
        }
        centre = {key: data[key] or None for key in ("name", "phone", "description")}
        try:
            centre, owner = CentreInput(**centre), Owner(**owner)
        except ValidationError as error:
            raise ValueError(_readable(error)) from None
        async with AsyncSessionLocal() as session:
            created, _ = await create_centre(session, centre, owner)
            await session.commit()
        return created


class UserAdmin(ModelView, model=User):
    """Accounts are created by centres. Here they are looked up and repaired."""

    name = "User"
    name_plural = "Users"
    icon = "fa-solid fa-user"
    can_create = False
    can_delete = False

    column_list = [
        User.first_name,
        User.last_name,
        User.phone_number,
        User.username,
        User.is_active,
        User.last_login_at,
    ]
    column_searchable_list = [
        User.first_name,
        User.last_name,
        User.phone_number,
        User.username,
    ]
    column_sortable_list = [User.created_at, User.last_login_at]
    column_details_exclude_list = [User.password_hash]
    column_export_exclude_list = [User.password_hash]
    form_columns = [
        User.first_name,
        User.last_name,
        User.phone_number,
        User.username,
        User.is_active,
        User.password_hash,
    ]
    form_overrides = {"password_hash": PasswordField}
    form_args = {"password_hash": {"label": "New password (empty: no change)"}}

    async def on_model_change(
        self, data: dict, model: User, is_created: bool, request: Request
    ) -> None:
        password = data.pop("password_hash", None)
        if password:
            data["password_hash"] = hash_password(password)
            data["password_changed_at"] = datetime.now(timezone.utc)
        data["username"] = data.get("username") or None
