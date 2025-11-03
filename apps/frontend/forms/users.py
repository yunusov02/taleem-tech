from wtforms import Form
from wtforms import StringField, RadioField, DateField, EmailField
from wtforms.validators import DataRequired, Length, NumberRange, Optional, InputRequired, Email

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

