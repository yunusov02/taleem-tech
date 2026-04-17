from typing import Any

from fastapi import Request
from apps.centre.models import Centre
from apps.types import UserTypes
from apps.users.models import Users

from sqladmin import ModelView, Admin
from wtforms import PasswordField, SelectField
from apps.auth.utils import get_password_hash


class CentreAdmin(ModelView, model=Centre):

    name = "Centre"
    name_plural = "Centres"
    icon = "fa-solid fa-building"

    column_list = [
        Centre.name,
        Centre.phone,
    ]
    
    search_fields = (
        Centre.name,
        Centre.phone, 
    )


class UsersAdmin(ModelView, model=Users):

    name = "User"
    name_plural = "Users"
    icon = "fa-solid fa-user"

    orderable_columns = [
        Users.username,
        Users.first_name,
        Users.last_name,
        Users.email,
    ]


    column_list = [
        Users.username,
        Users.first_name,
        Users.last_name,
        Users.phone_number,
        Users.email, 
        Users.is_active, 
    ]

    column_details_exclude_list = [
        Users.password_hash
    ]

    column_searchable_list = [
        Users.username,
        Users.first_name,
        Users.last_name,
        Users.email,
    ]

    column_sortable_list = [Users.created_at]

    form_overrides = {
        "title": SelectField,  # override field type
        "password_hash": PasswordField,
    }
    
    form_args = {
        "title": {
            "choices": [(user_type.value, user_type.value.replace('_', ' ').title()) 
                       for user_type in UserTypes]
        },
        "password_hash": {
            "label": "Password"
        }
    }

    async def on_model_change(self, data: dict, model: Users, is_created: bool, request: Request) -> None:
    
        if data.get("password_hash"):

            model.password_hash = get_password_hash(data["password_hash"])
            data['password_hash'] = model.password_hash

        return await super().on_model_change(data, model, is_created, request)

    




