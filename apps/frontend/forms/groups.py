from wtforms import Form
from wtforms import StringField, SelectField, DateField, DecimalField, TimeField
from wtforms.validators import DataRequired, NumberRange, Length, Optional

from apps.types import GroupPaymentTypes, Days


class GroupCreateForm(Form):

    name = StringField(label="Name", validators=[DataRequired(), Length(min=3, max=30)])
    
    course = SelectField(label="Course", choices=None, validators=[DataRequired()])
    room = SelectField(label="Room", choices=None)

    started_date = DateField("Start date", validators=[Optional()])
    end_date = DateField("End date", validators=[Optional()])

    payment_type = SelectField(
        label="Payment type", 
        choices=[(gr.value, gr.name) for gr in GroupPaymentTypes],
        validators=[DataRequired()]
    )

    amount = DecimalField(
        label="Amount", 
        validators=[NumberRange(min=1), DataRequired()]
    )

    teacher = SelectField(label="Teacher", choices=None)

    days = SelectField(
        label="Days",
        choices=[(day.value, day.name) for day in Days],
        validators=[DataRequired()]
    )

    times = TimeField(label="Time")





