from wtforms import BooleanField, Form, DateField, SelectField, validators

from apps.dependencies import SessionDependency
from apps.group.groups.service import GroupService
from apps.group.studentgroup.service import StudentGroupService
from apps.hr.service import BranchEmployeesService
from apps.types import AttendanceType, UserTypes
from apps.users.service import UserService


from wtforms import Form, SelectField
from wtforms import validators


class AttendanceForm(Form):

    teacher = SelectField(
        'Teacher',
        choices=[],
        validators=[validators.DataRequired()]
    )

    @classmethod
    async def create(cls, group_id: str, session, formdata=None):

        # Create empty form first
        form = cls(formdata=formdata)


        # --- Load group ---
        group = await GroupService.get_by_id(group_id, session)

        # --- Load students dynamically ---
        student_groups = await StudentGroupService.get_group_students_active(
            group_id, session, None
        )

        for sg in student_groups:
            student = sg.student
            field_name = f"{student.id}"
            full_name = f"{student.first_name} {student.last_name}"

            unbound = BooleanField(
                label="",
                default=True,
                description=full_name # store name here
            )

            form._fields[field_name] = unbound.bind(form, field_name)


        teachers = await BranchEmployeesService.get_employees_by_branch(
            group.branch_id, session, None, UserTypes.TEACHER
        )

        form.teacher.choices = [
            (str(t.employee.id), f"{t.employee.first_name} {t.employee.last_name}")
            for t in teachers
        ]

        if group.teacher_id:
            form.teacher.default = str(group.teacher_id)

        # IMPORTANT: call process after all fields exist
        form.process(formdata)

        return form



class AttendanceChangeForm(Form):
    
    @classmethod
    async def create(cls, lesson_student_id: str, session: SessionDependency):
        
        form = cls()
        return form