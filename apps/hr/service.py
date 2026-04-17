from apps.db.commands import custom_select
from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.service import BaseService
from sqlalchemy.orm import selectinload

from apps.types import UserTypes
from apps.users.models import Users

from .models import BranchEmployees, WorkDays, Attendance

from .schemas import (
    BranchEmployeeCreateSchema,
    BranchEmployeeReadSchema,
    BranchEmployeeUpdateSchema,
    BranchEmployeeDetailSchema,

    WorkDaysCreateSchema,
    WorkDaysUpdateSchema,
    WorkDaysReadSchema,
    AttendanceCreateSchema,
    AttendanceReadSchema,
    AttendanceUpdateSchema,
)


class BranchEmployeesService(
    BaseService[BranchEmployees, BranchEmployeeCreateSchema, BranchEmployeeUpdateSchema]
):
    model = BranchEmployees

    @classmethod
    async def get_employees_by_branch(
        cls, 
        branch_id: str, 
        session: SessionDependency, 
        commons: CommonParametersDependency,
        title: UserTypes | None = None
    ) -> list[BranchEmployeeReadSchema]:

        # Base query
        if title is  None:
            statement = custom_select(BranchEmployees, commons, BranchEmployees.branch_id == branch_id)
        else:
            statement = (
                custom_select(BranchEmployees, commons, BranchEmployees.branch_id == branch_id)
                .join(Users)
                .where(Users.title == title)
            )

        branch_employees = await session.exec(statement)

        return branch_employees.all()
    

    @classmethod
    async def get_employee_by_user_id(
        cls,
        user_id: str,
        session: SessionDependency
    ) -> BranchEmployees:
        
        statement = custom_select(BranchEmployees, None, BranchEmployees.employee_id == user_id)
        br_em = await session.exec(statement)
        
        return br_em.first()


class WorkDaysService(
    BaseService[WorkDays, WorkDaysCreateSchema, WorkDaysUpdateSchema]
):
    model = WorkDays


    @classmethod
    async def employee_work_days(
        cls, 
        branchemployee_id: str,
        session: SessionDependency
    ) -> list[WorkDaysReadSchema]:
        
        statement = custom_select(WorkDays, None, WorkDays.branchemployee_id == branchemployee_id)

        workdays = await session.exec(statement)

        return workdays.all()

class AttendancService(
    BaseService[Attendance, AttendanceCreateSchema, AttendanceUpdateSchema]
):
    model = Attendance


    @classmethod
    async def employee_attendance(
        cls,
        branch_employee_id: str,
        session: SessionDependency
    ) -> list[AttendanceReadSchema]:
        
        statement = custom_select(Attendance, None, Attendance.branchemployee_id == branch_employee_id)

        attendances = await session.exec(statement)
        
        return attendances.all()
