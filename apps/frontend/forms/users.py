from wtforms import Form, SelectField, SelectMultipleField, BooleanField
from wtforms import StringField, RadioField, DateField, EmailField
from wtforms.validators import DataRequired, Length, NumberRange, Optional, InputRequired, Email

from apps.dependencies import SessionDependency
from apps.frontend.views import users
from apps.types import UserTypes


class UserCreateForm(Form):
    first_name = StringField(
    label="First Name", 
        validators=[DataRequired(), Length(min=2, max=50)]
    )

    last_name = StringField(
        label="Last Name", 
        validators=[DataRequired(), Length(min=2, max=50)]
    )

    username = StringField(
        label="Username",
        validators=[DataRequired(), Length(min=2, max=50)]
    )

    email = EmailField(
        label="Email",
        validators=[DataRequired(), Email()]
    )

    phone_number = StringField(
        "Phone Number",
        validators=[DataRequired(), Length(min=10, max=15)]
    )

    title = RadioField(
        "Title",
        choices=[(user_type.value, user_type.name) for user_type in UserTypes],
        validators=[DataRequired()],
    )

    active = RadioField(
        "Active",
        choices=[(True, "Yes"), (False, "No")],
        validators=[DataRequired()]
    )


class BranchEmployeeForm(Form):
    pass

    @classmethod
    async def create(
        cls,
        branch_id: str,
        centre_id: str,
        session: SessionDependency,
        formdata=None,
    ):
        
        from apps.hr.service import BranchEmployeesService

        # Create empty form first
        form = cls(formdata=formdata)

        # Load users not in this branch
        users = await BranchEmployeesService.get_users_not_in_branch(
            branch_id=branch_id,
            centre_id=centre_id,
            session=session
        )

        # Dynamically add a checkbox field for each user
        for user in users:
            field_name = str(user.id)
            full_name = f"{user.first_name} {user.last_name} ({user.title})"
            
            unbound = BooleanField(
                label="",
                default=False,
                description=full_name  # store name here
            )
            
            form._fields[field_name] = unbound.bind(form, field_name)

        # IMPORTANT: call process after all fields exist
        form.process(formdata)

        return form
    
