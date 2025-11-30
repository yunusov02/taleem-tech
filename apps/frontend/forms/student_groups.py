from wtforms import Form, SelectField
from wtforms import StringField, RadioField, DateField
from wtforms.validators import DataRequired, Length, NumberRange, Optional, InputRequired
from apps.group.groups.service import GroupService

from apps.dependencies import SessionDependency
from apps.types import StudentType, GenderType


class StudentGroupForm(Form):

    group = SelectField(label="Group", choices=None, validators=[DataRequired()])

    active = RadioField(
        "Active",
        choices=[("true", "Active"), ("false", "Inactive")],
        validators=[DataRequired()],
    )


    @classmethod
    async def create(cls, branch_id: str, session: SessionDependency, obj=None, formdata=None):
        
        groups = await GroupService.get_groups_by_branch(branch_id, session, None)

        form = cls(obj=obj, formdata=formdata)

        form.group.choices = [(gr.id, gr.name) for gr in groups]

        if obj:
            form.group.data = obj.group_id
            form.active.data = "true" if obj.active else "false"

        return form

