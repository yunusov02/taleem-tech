"""Keeps every centre inside its own data.

Most tables do not store `centre_id` yet, so the owner is found by following
foreign keys. Stage 1 adds the column everywhere; then only `belongs_to` changes.
"""

import uuid
from typing import Annotated, Any, TypeVar

from fastapi import Depends, Path
from sqlalchemy import ColumnElement
from sqlmodel import SQLModel, select

from apps.auth.dependencies import CurrentUserDependency
from apps.branch.models import Branch
from apps.centre.models import Centre
from apps.course.models import Course
from apps.dependencies import SessionDependency
from apps.errors import ResourceNotFound
from apps.finance.models import Expense, Invoice, Salary
from apps.group.groups.models import Group, GroupTimes
from apps.group.studentgroup.models import StudentGroup
from apps.hr.models import Attendance, BranchEmployees, WorkDays
from apps.lessons.models import Lessons
from apps.marketing.models import Leads
from apps.payments.payment.models import Payment
from apps.room.models import Room
from apps.student.models import Student, StudentInfo
from apps.users.models import Users

ModelType = TypeVar("ModelType", bound=SQLModel)

# model -> (its foreign key, the model that key points to)
PARENTS: dict[type[SQLModel], tuple[Any, type[SQLModel]]] = {
    Room: (Room.branch_id, Branch),
    Student: (Student.branch_id, Branch),
    Group: (Group.branch_id, Branch),
    Payment: (Payment.branch_id, Branch),
    Leads: (Leads.branch_id, Branch),
    Invoice: (Invoice.branch_id, Branch),
    Expense: (Expense.branch_id, Branch),
    Salary: (Salary.branch_id, Branch),
    BranchEmployees: (BranchEmployees.branch_id, Branch),
    StudentInfo: (StudentInfo.student_id, Student),
    GroupTimes: (GroupTimes.group_id, Group),
    StudentGroup: (StudentGroup.group_id, Group),
    Lessons: (Lessons.group_id, Group),
    WorkDays: (WorkDays.branchemployee_id, BranchEmployees),
    Attendance: (Attendance.branchemployee_id, BranchEmployees),
}


def belongs_to(model: type[SQLModel], centre_id: uuid.UUID) -> ColumnElement[bool]:
    """SQL condition: the row is owned by this centre."""
    if model is Centre:
        return Centre.id == centre_id
    if model in (Branch, Course, Users):
        return model.centre_id == centre_id

    foreign_key, parent = PARENTS[model]
    return foreign_key.in_(select(parent.id).where(belongs_to(parent, centre_id)))


class Tenant:
    """The current user together with the centre they are limited to."""

    def __init__(self, user: CurrentUserDependency, session: SessionDependency):
        self.user = user
        self.centre_id = user.centre_id
        self.session = session

    def owns(self, model: type[SQLModel]) -> ColumnElement[bool]:
        """Filter for list queries."""
        return belongs_to(model, self.centre_id)

    async def get(self, model: type[ModelType], obj_id: uuid.UUID) -> ModelType:
        """Load a row of this centre. A foreign row looks like a missing one."""
        statement = select(model).where(
            model.id == obj_id, model.deleted_at.is_(None), self.owns(model)
        )
        obj = (await self.session.exec(statement)).first()
        if obj is None:
            raise ResourceNotFound(model.__name__)
        return obj

    async def check(self, *references: tuple[type[SQLModel], uuid.UUID | None]) -> None:
        """Verify ids that came in a request body. None (not sent) is skipped."""
        for model, obj_id in references:
            if obj_id is not None:
                await self.get(model, obj_id)


TenantDependency = Annotated[Tenant, Depends()]


def owned(model: type[ModelType], parameter: str):
    """Dependency that turns a path parameter into an object of this centre."""

    async def load(
        obj_id: Annotated[uuid.UUID, Path(alias=parameter)], tenant: TenantDependency
    ) -> ModelType:
        return await tenant.get(model, obj_id)

    return Depends(load)


OwnedCentre = Annotated[Centre, owned(Centre, "centre_id")]
OwnedBranch = Annotated[Branch, owned(Branch, "branch_id")]
OwnedRoom = Annotated[Room, owned(Room, "room_id")]
OwnedCourse = Annotated[Course, owned(Course, "course_id")]
OwnedUser = Annotated[Users, owned(Users, "user_id")]
OwnedStudent = Annotated[Student, owned(Student, "student_id")]
OwnedStudentInfo = Annotated[StudentInfo, owned(StudentInfo, "student_info_id")]
OwnedGroup = Annotated[Group, owned(Group, "group_id")]
OwnedGroupTimes = Annotated[GroupTimes, owned(GroupTimes, "group_times_id")]
OwnedStudentGroup = Annotated[StudentGroup, owned(StudentGroup, "studentgroup_id")]
OwnedLesson = Annotated[Lessons, owned(Lessons, "lesson_id")]
OwnedPayment = Annotated[Payment, owned(Payment, "payment_id")]
OwnedLead = Annotated[Leads, owned(Leads, "lead_id")]
OwnedInvoice = Annotated[Invoice, owned(Invoice, "invoice_id")]
OwnedExpense = Annotated[Expense, owned(Expense, "expense_id")]
OwnedSalary = Annotated[Salary, owned(Salary, "salary_id")]
OwnedEmployee = Annotated[
    BranchEmployees, owned(BranchEmployees, "branch_employee_id")
]
OwnedWorkDay = Annotated[WorkDays, owned(WorkDays, "work_day_id")]
OwnedAttendance = Annotated[Attendance, owned(Attendance, "attendance_id")]
