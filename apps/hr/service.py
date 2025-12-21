from sqlmodel import select
from apps.branch.models import Branch
from apps.db.commands import custom_delete, custom_select
from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.service import BaseService
from sqlalchemy.orm import selectinload

from apps.types import SalaryTypes, UserTypes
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
    async def get_branch_employee_by_user_and_branch(
        cls,
        user_id: str,
        branch_id: str,
        session: SessionDependency
    ) -> BranchEmployeeDetailSchema | None:
        
        statement = (
            custom_select(BranchEmployees, None)
            .where(BranchEmployees.employee_id == user_id)
            .where(BranchEmployees.branch_id == branch_id)
        )

        branch_employee = await session.exec(statement)

        return branch_employee.first()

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
    async def get_branch_employee_and_branch(
        cls,
        employee_id: str,
        branch_id: str,
        session: SessionDependency
    ) -> Branch:
        
        statement = (
            select(Branch)
            .join(BranchEmployees, Branch.id == BranchEmployees.branch_id)
            .where(BranchEmployees.branch_id == branch_id)
            .where(BranchEmployees.employee_id == employee_id)
        )

        branch = await session.exec(statement)

        return branch.first()


    @classmethod
    async def get_users_not_in_branch(
        cls,
        branch_id: str,
        centre_id: str,
        session: SessionDependency,
    ) -> list[Users]:
        """Get all users in the centre who are NOT assigned to the specified branch"""
        
        # Subquery to get all user IDs already in this branch
        subquery = (
            select(BranchEmployees.employee_id)
            .where(BranchEmployees.branch_id == branch_id)
            .where(BranchEmployees.deleted_at == None)
        )
        
        # Get users NOT in the subquery
        statement = (
            select(Users)
            .where(Users.centre_id == centre_id)
            .where(Users.title != UserTypes.CEO.value)
            .where(Users.id.not_in(subquery))
        )

        users = await session.exec(statement)

        return users.all()



    @classmethod
    async def get_first_employee(
        cls,
        user_id: str,
        session: SessionDependency
    ) -> BranchEmployees:
        
        statement = custom_select(BranchEmployees, None, BranchEmployees.employee_id == user_id)
        br_em = await session.exec(statement)
        
        return br_em.first()

    @classmethod
    async def get_employees_by_user_id(
        cls,
        user_id: str,
        session: SessionDependency
    ) -> list[BranchEmployees]:
        """Get all branch employees records for a user (for multi-branch employees)"""
        statement = custom_select(BranchEmployees, None, BranchEmployees.employee_id == user_id)
        br_em = await session.exec(statement)
        
        return br_em.all()
    


    @classmethod
    async def delete(
        cls,
        obj_id: str,
        session: SessionDependency
    ):
        db_obj = await cls.get_by_id(obj_id, session)
        if not db_obj:
            return False
        
        if db_obj.branch.manager_id == db_obj.employee_id:
            raise Exception("Cannot delete branch employee who is the branch manager.") 

        custom_delete(db_obj)
        await session.commit()


    @classmethod
    async def update(
        cls,
        obj_id: str,
        obj_in: BranchEmployeeUpdateSchema,
        session: SessionDependency
    ) -> BranchEmployees | None:
        
        if obj_in.salary_type == SalaryTypes.FIXED:
            obj_in.percentage = 0

        update_branch_employee = await super().update(obj_id, obj_in, session)

        return update_branch_employee


    @classmethod
    async def create(
        cls,
        obj_in: BranchEmployeeCreateSchema,
        session: SessionDependency
    ):
        if obj_in.salary_type == SalaryTypes.FIXED:
            obj_in.percentage = 0
        
        created_branch_employee = await super().create(obj_in, session)

        return created_branch_employee
    
    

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
