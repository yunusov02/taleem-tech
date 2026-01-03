from wtforms import DateField, Form, IntegerField, RadioField, StringField
from wtforms.validators import DataRequired, NumberRange

from src.core.types import PaymentStatus, PaymentTypes


class PaymentCreateForm(Form):
    amount = IntegerField(label="Amount", validators=[DataRequired(), NumberRange(1)])
    type = RadioField(
        label="Type",
        choices=[(ty.value, ty.name) for ty in PaymentTypes],
        validators=[DataRequired()],
    )
