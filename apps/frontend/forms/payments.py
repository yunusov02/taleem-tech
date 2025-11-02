from wtforms import Form
from wtforms import StringField, RadioField, DateField, IntegerField, DecimalField
from wtforms.validators import DataRequired, NumberRange

from apps.types import PaymentTypes, PaymentStatus


class PaymentCreateForm(Form):
    amount = DecimalField(label="Amount", validators=[DataRequired(), NumberRange(1)])
    type = RadioField(label="Type", choices=[(ty.value, ty.name) for ty in PaymentTypes])
    status = RadioField(label="Status", choices=[(st.value, st.name) for st in PaymentStatus])

