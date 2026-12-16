"""Builds one complete centre: every table that the API exposes has a row."""

from dataclasses import dataclass, field
from datetime import date, time
from decimal import Decimal

from apps.auth.utils import get_password_hash
from apps.branch.models import Branch
from apps.centre.models import Centre
from apps.course.models import Course
from apps.finance.models import Expense, Invoice, Salary
from apps.group.groups.models import Group, GroupTimes
from apps.group.studentgroup.models import StudentGroup
from apps.hr.models import Attendance, BranchEmployees, WorkDays
from apps.lessons.models import LessonStudents, Lessons
from apps.marketing.models import Leads
from apps.payments.payment.models import Payment
from apps.room.models import Room
from apps.student.models import Student, StudentInfo
from apps.types import UserTypes

from apps.users.models import Users

# bcrypt is slow on purpose, so one hash is shared by all test users.
PASSWORD_HASH = get_password_hash("password")


@dataclass
class World:
    centre: Centre = None
    branch: Branch = None
    users: dict[UserTypes, Users] = field(default_factory=dict)
    room: Room = None
    course: Course = None
    student: Student = None
    student_info: StudentInfo = None
    bare_student: Student = None  # has no StudentInfo row and no group
    group: Group = None
    group_time: GroupTimes = None
    student_group: StudentGroup = None
    lesson: Lessons = None
    lesson_student: LessonStudents = None
    payment: Payment = None
    lead: Leads = None
    invoice: Invoice = None
    expense: Expense = None
    salary: Salary = None
    employee: BranchEmployees = None
    work_day: WorkDays = None
    attendance: Attendance = None

    @property
    def ids(self) -> dict[str, str]:
        """Path parameter name -> id of this centre's object."""
        return {
            "centre_id": str(self.centre.id),
            "branch_id": str(self.branch.id),
            "room_id": str(self.room.id),
            "course_id": str(self.course.id),
            "user_id": str(self.users[UserTypes.TEACHER].id),
            "student_id": str(self.student.id),
            "student_info_id": str(self.student_info.id),
            "group_id": str(self.group.id),
            "group_times_id": str(self.group_time.id),
            "studentgroup_id": str(self.student_group.id),
            "lesson_id": str(self.lesson.id),
            "payment_id": str(self.payment.id),
            "lead_id": str(self.lead.id),
            "invoice_id": str(self.invoice.id),
            "expense_id": str(self.expense.id),
            "salary_id": str(self.salary.id),
            "branch_employee_id": str(self.employee.id),
            "work_day_id": str(self.work_day.id),
            "attendance_id": str(self.attendance.id),
        }


async def build_centre(session, name: str) -> World:
    w = World()

    async def add(obj):
        session.add(obj)
        await session.flush()
        return obj

    w.centre = await add(Centre(name=name))

    for index, title in enumerate(UserTypes):
        w.users[title] = await add(
            Users(
                first_name=title.value,
                last_name=name,
                username=f"{name}-{title.value}",
                password_hash=PASSWORD_HASH,
                phone_number=f"+99890123450{index}",
                centre_id=w.centre.id,
                title=title.value,
            )
        )
    ceo = w.users[UserTypes.CEO]
    teacher = w.users[UserTypes.TEACHER]

    w.branch = await add(
        Branch(name=f"{name} branch", centre_id=w.centre.id, manager_id=ceo.id)
    )
    w.room = await add(Room(name="Room 1", capacity=12, branch_id=w.branch.id))
    w.course = await add(Course(name="English", centre_id=w.centre.id))

    person = dict(phone_number="+998901112233", branch_id=w.branch.id, status="active")
    w.student = await add(Student(first_name="Ali", last_name="Valiyev", **person))
    w.student_info = await add(StudentInfo(student_id=w.student.id, notes="note"))
    w.bare_student = await add(Student(first_name="Vali", last_name="Aliyev", **person))

    w.group = await add(
        Group(
            name=f"{name} group",
            course_id=w.course.id,
            room_id=w.room.id,
            branch_id=w.branch.id,
            author_id=ceo.id,
            teacher_id=teacher.id,
            payment_type="monthly",
            amount=600_000,
        )
    )
    w.group_time = await add(
        GroupTimes(
            group_id=w.group.id,
            start_time=time(9),
            end_time=time(10),
            week_days="monday",
        )
    )
    w.student_group = await add(
        StudentGroup(student_id=w.student.id, group_id=w.group.id, author_id=ceo.id)
    )
    w.lesson = await add(
        Lessons(
            group_id=w.group.id,
            teacher_id=teacher.id,
            author_id=ceo.id,
            lesson_date=date(2026, 12, 1),
            made=True,
        )
    )
    w.lesson_student = await add(
        LessonStudents(
            lesson_id=w.lesson.id,
            student_id=w.student.id,
            here="here",
            amount=Decimal("50000.00"),
        )
    )
    w.payment = await add(
        Payment(
            amount=Decimal("100000"),
            student_id=w.student.id,
            author_id=ceo.id,
            branch_id=w.branch.id,
        )
    )
    w.student.balance = Decimal("100000")
    w.lead = await add(
        Leads(
            name="Lead",
            phone_number="+998901112233",
            branch_id=w.branch.id,
            course_id=w.course.id,
            author_id=ceo.id,
        )
    )
    w.invoice = await add(
        Invoice(
            manager_id=ceo.id,
            author_id=ceo.id,
            branch_id=w.branch.id,
            amount=1000,
            description="books",
        )
    )
    w.expense = await add(Expense(name="Rent", amount=1000, branch_id=w.branch.id))
    w.salary = await add(
        Salary(
            employee_id=teacher.id,
            manager_id=ceo.id,
            branch_id=w.branch.id,
            amount=1000,
        )
    )
    w.employee = await add(
        BranchEmployees(employee_id=teacher.id, branch_id=w.branch.id)
    )
    w.work_day = await add(
        WorkDays(
            branchemployee_id=w.employee.id,
            day="monday",
            start_time=time(9),
            end_time=time(18),
        )
    )
    # start/end are nullable in the database: an absent employee has neither.
    w.attendance = await add(
        Attendance(branchemployee_id=w.employee.id, here="absent", day="monday")
    )
    await session.commit()
    return w
