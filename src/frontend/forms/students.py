from wtforms import DateField, Form, RadioField, StringField
from wtforms.validators import (
    DataRequired,
    InputRequired,
    Length,
    NumberRange,
    Optional,
)

from src.core.types import GenderType, StudentType


class StudentCreateForm(Form):
    first_name = StringField(
        "First Name", validators=[DataRequired(), Length(min=1, max=50)]
    )

    last_name = StringField(
        "Last Name", validators=[DataRequired(), Length(min=1, max=50)]
    )

    phone_number = StringField(
        "Phone Number", validators=[DataRequired(), Length(min=10, max=15)]
    )

    status = RadioField(
        "Status",
        choices=[
            (student_type.value, student_type.name) for student_type in StudentType
        ],
        validators=[DataRequired()],
    )

    # Student Additional Information
    address = StringField("Address", validators=[Optional(), Length(max=200)])
    birthday = DateField("Birthday", format="%Y-%m-%d", validators=[Optional()])
    gender = RadioField(
        "Gender",
        choices=[(gender.value, gender.name) for gender in GenderType],
        validators=[Optional()],
    )
    guardian_name = StringField("Guardian Name", validators=[Optional()])
    guardian_phone = StringField("Guardian Phone", validators=[Optional()])
    notes = StringField("Notes", validators=[Optional(), Length(max=500)])
