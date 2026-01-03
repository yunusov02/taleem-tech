from wtforms import DateField, Form, IntegerField, RadioField, SelectField, StringField
from wtforms.validators import (
    DataRequired,
    InputRequired,
    Length,
    NumberRange,
    Optional,
)

from src.apps.group.groups.service import GroupService
from src.core.dependencies import SessionDependency
from src.core.types import GenderType, StudentType


class StudentGroupForm(Form):

    group = SelectField(label="Group", choices=None, validators=[DataRequired()])

    active = RadioField(
        "Active",
        choices=[("true", "Active"), ("false", "Inactive")],
        validators=[DataRequired()],
    )

    @classmethod
    async def create(
        cls, branch_id: str, session: SessionDependency, obj=None, formdata=None
    ):

        groups = await GroupService.get_groups_by_branch(branch_id, session, None)

        form = cls(obj=obj, formdata=formdata)

        form.group.choices = [(gr.id, gr.name) for gr in groups]

        if obj:
            form.group.data = obj.group_id
            form.active.data = "true" if obj.active else "false"

        return form


class DiscountStudentGroupForm(Form):

    amount = IntegerField(
        label="Discount Amount",
        validators=[
            DataRequired(),
            NumberRange(min=0, max=1_000_000),
        ],
    )

    start_time = DateField(
        label="Start Date", format="%Y-%m-%d", validators=[Optional()]
    )

    end_time = DateField(label="End Date", format="%Y-%m-%d", validators=[Optional()])
