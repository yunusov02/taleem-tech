from wtforms import Form, IntegerField, SelectField
from wtforms import StringField
from wtforms.validators import DataRequired, Length, NumberRange, Optional, InputRequired, Email

from apps.course.service import CourseService
from apps.dependencies import SessionDependency
from apps.types import UserTypes
from apps.users.service import UserService


class BranchCreateForm(Form):
    
    name = StringField(label="Name", validators=[DataRequired()])
    location = StringField(label="Location", validators=[Optional()])
    manager = SelectField(
        label="Manager", 
        choices=[],
        validators=[DataRequired()]
    )

    @classmethod
    async def create(cls, centre_id, session):
        managers = await UserService.get_users_by_centre(
            centre_id, session, None, title=UserTypes.MANAGER
        )

        form = cls()
    
        form.manager.choices = [
            (m.id, f"{m.first_name} {m.last_name}") for m in managers
        ]
    
        return form
    

class RoomCreateForm(Form):
    name = StringField(label="Name", validators=[DataRequired(), Length(2, 30)])
    capacity = IntegerField(label="Capacity", validators=[Optional(), NumberRange(min=1)])

    
    
class CourseCreateForm(Form):

    name = StringField(label="Name", validators=[DataRequired(), Length(min=1, max=50)])

    parent = SelectField(
        label="Parent Course",
        choices=[("", "-")],
        validators=[Optional()]
    )

    @classmethod
    async def create(cls, centre_id: str, session: SessionDependency, obj=None, formdata=None):

        courses = await CourseService.get_course_by_centre_mixed(centre_id, session)

        form = cls(obj=obj, formdata=formdata)

        form.parent.choices += [
            (c.id, c.name) for c in courses
        ]

        return form