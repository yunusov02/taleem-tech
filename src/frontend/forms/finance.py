from wtforms import (
    BooleanField,
    DecimalField,
    Form,
    IntegerField,
    SelectField,
    StringField,
    TextAreaField,
)
from wtforms.validators import DataRequired, InputRequired, Length, NumberRange

from src.core.types import ExpenseCategory, ExpenseFrequency, InvoiceTypes, SalaryTypes


class InvoiceForm(Form):
    type = SelectField(
        "Invoice Type",
        choices=[(it.value, it.name.replace("_", " ").title()) for it in InvoiceTypes],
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


class ExpenseForm(Form):
    name = StringField(
        "Expense Name",
        validators=[DataRequired(), Length(max=100)],
    )

    amount = IntegerField(
        "Amount",
        validators=[DataRequired(), NumberRange(min=0)],
    )

    category = SelectField(
        "Expense Category",
        choices=[
            (ec.value, ec.name.replace("_", " ").title()) for ec in ExpenseCategory
        ],
        validators=[DataRequired()],
    )
    frequency = SelectField(
        "Expense Frequency",
        choices=[
            (ef.value, ef.name.replace("_", " ").title()) for ef in ExpenseFrequency
        ],
        validators=[DataRequired()],
    )
    description = TextAreaField(
        "Description",
        validators=[Length(max=500)],
    )

    active = BooleanField(
        "Active",
        default=True,
    )


class SalaryForm(Form):
    amount = IntegerField(
        "Salary Amount",
        validators=[InputRequired(), NumberRange(min=0)],
    )

    bonus = IntegerField(
        "Bonus Amount",
        validators=[NumberRange(min=0)],
    )


class SalaryTypeChangeForm(Form):

    salary_type = SelectField(
        "Salary Type",
        choices=[
            (st.value, st.name.replace("_", " ").title()) for st in list(SalaryTypes)
        ],
        validators=[DataRequired()],
    )

    base_salary = IntegerField(
        "Base Salary",
        validators=[DataRequired(), NumberRange(min=0)],
    )

    percentage = IntegerField(
        "Percentage",
        validators=[InputRequired(), NumberRange(min=0, max=100)],
    )

    @classmethod
    async def create(cls, formdata=None, obj=None):
        form = cls(formdata=formdata, obj=obj)

        if obj and not formdata:
            form.salary_type.data = obj.salary_type
            form.base_salary.data = obj.base_salary
            form.percentage.data = (
                obj.percentage if obj.salary_type == SalaryTypes.PERCENTAGE else 0
            )

        return form
