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
    async def create(cls, group_id: str, session, formdata=None, lesson_id: str = None):
        # Create empty form first
        form = cls(formdata=formdata)

        # --- Load group ---
        group = await GroupService.get_by_id(group_id, session)
        
        # --- Load students dynamically ---
        lesson_student_dict = {}
        if lesson_id:
            # Load existing attendance data
            from apps.lessons.service import LessonStudentService
            lesson_students = await LessonStudentService.get_lesson_students(lesson_id, session, None)
            lesson_student_dict = {str(ls.student_id): f"{ls.student.first_name} {ls.student.last_name}" 
                                   for ls in lesson_students}

        else:
            student_groups = await StudentGroupService.get_group_students_active(group_id, session, None)
            lesson_student_dict = {str(sg.student.id): f"{sg.student.first_name} {sg.student.last_name}" 
                                   for sg in student_groups}

        for student_id, full_name in lesson_student_dict.items():            
            field_name = f"{student_id}"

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

