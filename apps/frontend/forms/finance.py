from wtforms import IntegerField, IntegerField, SelectField, DecimalField, StringField, TextAreaField, Form
from wtforms.validators import DataRequired, Length, NumberRange


from apps.types import InvoiceTypes


class InvoiceForm(Form):
    type = SelectField(
        "Invoice Type",
        choices=[
            (it.value, it.name.replace('_', ' ').title()) for it in InvoiceTypes
        ],
        validators=[DataRequired()],
    )
    amount = IntegerField(
        "Amount",
        validators=[DataRequired(), NumberRange(min=0)],
    )
    description = TextAreaField(
        "Description",
        validators=[Length(max=500)],
    )


