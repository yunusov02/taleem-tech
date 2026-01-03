from wtforms import Form, SelectField, StringField, TextAreaField, validators

from src.apps.course.service import CourseService
from src.core.types import LeadSource, LeadStatus
from src.core.validator import uz_phone_validator


class LeadForm(Form):

    course = SelectField("Course", choices=[], validators=[validators.DataRequired()])
    status = SelectField("Status", choices=[], validators=[validators.DataRequired()])
    source = SelectField("Source", choices=[], validators=[validators.DataRequired()])
    phone_number = StringField(
        "Phone Number", [validators.DataRequired(), validators.Length(min=5, max=15)]
    )
    name = StringField("Name", [validators.Optional(), validators.Length(max=500)])
    notes = TextAreaField("Notes", [validators.Optional(), validators.Length(max=2000)])

    @classmethod
    async def create(cls, centre_id, session, formdata=None, obj=None):

        courses = await CourseService.get_course_by_centre_mixed(centre_id, session)

        course_choices = [(str(course.id), course.name) for course in courses]

        status_choices = [
            (LeadStatus.NEW.value, LeadStatus.NEW.name.replace("_", " ").title())
        ]
        source_choices = [
            (source.value, source.name.replace("_", " ").title())
            for source in LeadSource
        ]

        form = cls(formdata=formdata, obj=obj)

        form.course.choices = course_choices
        form.status.choices = status_choices
        form.source.choices = source_choices

        return form

    def validate_phone_number(self, field):
        phone = self.parse_phone_number()
        if not phone.isdigit():
            raise validators.ValidationError("Phone number must contain only digits.")
        if len(phone) < 5 or len(phone) > 15:
            raise validators.ValidationError(
                "Phone number must be between 5 and 15 digits long."
            )

        try:
            uz_phone_validator(phone)
        except ValueError:
            raise validators.ValidationError("Invalid Uzbekistan phone number format.")

    def parse_phone_number(self):
        phone = self.phone_number.data
        phone = (
            phone.replace(" ", "").replace("-", "").replace("(", "").replace(")", "")
        )
        return phone.lstrip("+")
