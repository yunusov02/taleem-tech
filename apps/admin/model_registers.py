from apps.centre.models import Centre
from apps.types import UserTypes
from apps.users.models import Users
from .models import AdminUser

from sqladmin import ModelView, Admin
from wtforms import SelectField
from apps.auth.utils import get_password_hash


class CentreAdmin(ModelView, model=Centre):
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
    
    column_filters = [
        Users.username,
        Users.first_name,
        Users.last_name,
        Users.email
    ]

    column_sortable_list = [Users.created_at]

    form_overrides = {
        "title": SelectField,  # override field type``
    }
    
    form_args = {
        "title": {
            "choices": [(user_type.value, user_type.value.replace('_', ' ').title()) 
                       for user_type in UserTypes]
        }
    }







def register_admin_models(admin: Admin):
    admin.add_view(CentreAdmin)
    admin.add_view(UsersAdmin)




