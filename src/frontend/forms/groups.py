from wtforms import (
    DateField,
    Form,
    IntegerField,
    SelectField,
    SelectMultipleField,
    StringField,
    TimeField,
    widgets,
)
from wtforms.validators import DataRequired, Length, NumberRange, Optional

from src.apps.course.service import CourseService
from src.apps.hr.service import BranchEmployeesService
from src.apps.room.service import RoomService
from src.core.dependencies import SessionDependency
from src.core.types import Days, GroupPaymentTypes, UserTypes, WeekDays


class GroupCreateForm(Form):

    name = StringField(label="Name", validators=[DataRequired(), Length(min=3, max=30)])

    course = SelectField(label="Course", choices=None, validators=[DataRequired()])
    room = SelectField(label="Room", choices=None)

    started_date = DateField("Start date", validators=[Optional()])
    end_date = DateField("End date", validators=[Optional()])

    payment_type = SelectField(
        label="Payment type",
        choices=[(gr.value, gr.name) for gr in GroupPaymentTypes],
        validators=[DataRequired()],
    )

    amount = IntegerField(
        label="Amount", validators=[NumberRange(min=1), DataRequired()]
    )

    teacher = SelectField(label="Teacher", choices=None)

    @classmethod
    async def create(
        cls,
        branch_id: str,
        centre_id: str,
        session: SessionDependency,
        obj=None,
        formdata=None,
    ):

        courses = await CourseService.get_course_by_centre_mixed(centre_id, session)
        rooms = await RoomService.get_rooms_by_branch(branch_id, session, None)
        teachers = await BranchEmployeesService.get_employees_by_branch(
            branch_id, session, None
        )

        # Create form with formdata only (not obj)
        form = cls(formdata=formdata)

        # Set choices first
        form.course.choices = [(str(cr.id), cr.name) for cr in courses]
        form.room.choices = [(str(r.id), r.name) for r in rooms]
        form.teacher.choices = [
            (str(t.employee.id), f"{t.employee.first_name} {t.employee.last_name}")
            for t in teachers
        ]

        # Only set data when editing (GET request without formdata)
        if obj and not formdata:
            form.name.data = obj.name
            form.course.data = str(obj.course_id)
            form.room.data = str(obj.room_id)
            form.teacher.data = str(obj.teacher_id)
            form.started_date.data = obj.started_date
            form.end_date.data = obj.end_date
            form.payment_type.data = obj.payment_type
            form.amount.data = obj.amount

        return form


class GroupTimeCreateForm(Form):

    week_days = SelectMultipleField(
        label="Select Days",
        choices=[(d.value, d.name.title()) for d in WeekDays],
        option_widget=widgets.CheckboxInput(),
        widget=widgets.ListWidget(prefix_label=False),
    )

    start_time = TimeField(label="Start Time", validators=[DataRequired()])
    end_time = TimeField(label="End Time", validators=[DataRequired()])

    def validate(self, extra_validators=None):
        rv = super().validate()

        if not rv:
            return False

        if self.start_time.data >= self.end_time.data:
            self.end_time.errors.append("End Time must be later than start time")
            return False

        return True
