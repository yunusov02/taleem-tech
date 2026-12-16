from fastapi import APIRouter, status

from apps.auth.dependencies import PAYROLL_READERS, STAFF_READERS, STAFFING
from apps.auth.tenancy import (
    OwnedAttendance,
    OwnedEmployee,
    OwnedWorkDay,
    TenantDependency,
)
from apps.branch.models import Branch
from apps.dependencies import SessionDependency
from apps.finance.schemas import SalaryDetailSchema
from apps.finance.service import SalaryService
from apps.users.models import Users

from .models import BranchEmployees
from .schemas import (
    AttendanceCreateSchema,
    AttendanceReadSchema,
    AttendanceUpdateSchema,
    BranchEmployeeCreateSchema,
    BranchEmployeeDetailSchema,
    BranchEmployeeReadSchema,
    BranchEmployeeUpdateSchema,
    WorkDaysCreateSchema,
    WorkDaysReadSchema,
    WorkDaysUpdateSchema,
)
from .service import AttendancService, BranchEmployeesService, WorkDaysService

branchemployees = APIRouter()
workdays = APIRouter()
attendances = APIRouter()


@branchemployees.post(
    "/",
    response_model=BranchEmployeeReadSchema,
    status_code=status.HTTP_201_CREATED,
    dependencies=[STAFFING],
)
async def create_branch_employee(
    branch_employee_data: BranchEmployeeCreateSchema,
    session: SessionDependency,
    tenant: TenantDependency,
):
    await tenant.check(
        (Branch, branch_employee_data.branch_id),
        (Users, branch_employee_data.employee_id),
    )
    return await BranchEmployeesService.create(branch_employee_data, session)


@branchemployees.put(
    "/{branch_employee_id}",
    response_model=BranchEmployeeReadSchema,
    dependencies=[STAFFING],
)
async def update_branch_employee(
    branch_employee: OwnedEmployee,
    branch_employee_data: BranchEmployeeUpdateSchema,
    session: SessionDependency,
):
    return await BranchEmployeesService.update(
        branch_employee.id, branch_employee_data, session
    )


@branchemployees.delete(
    "/{branch_employee_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[STAFFING],
)
async def delete_branch_employee(
    branch_employee: OwnedEmployee, session: SessionDependency
) -> None:
    await BranchEmployeesService.delete(branch_employee.id, session)


@branchemployees.get(
    "/{branch_employee_id}",
    response_model=BranchEmployeeDetailSchema,
    dependencies=[STAFF_READERS],
)
async def get_branch_employee_by_id(branch_employee: OwnedEmployee):
    return branch_employee


@branchemployees.get(
    "/{branch_employee_id}/work_days",
    response_model=list[WorkDaysReadSchema],
    dependencies=[STAFF_READERS],
)
async def get_employee_work_days(
    branch_employee: OwnedEmployee, session: SessionDependency
):
    return await WorkDaysService.employee_work_days(branch_employee.id, session)


@branchemployees.get(
    "/{branch_employee_id}/attendance",
    response_model=list[AttendanceReadSchema],
    dependencies=[STAFF_READERS],
)
async def get_employee_attendance(
    branch_employee: OwnedEmployee, session: SessionDependency
):
    return await AttendancService.employee_attendance(branch_employee.id, session)


@branchemployees.get(
    "/{branch_employee_id}/salaries",
    response_model=list[SalaryDetailSchema],
    dependencies=[PAYROLL_READERS],
)
async def get_employee_salary(
    branch_employee: OwnedEmployee, session: SessionDependency
):
    return await SalaryService.get_salaries_by_branch_employee(
        branch_employee.id, session
    )


# ===========================================================
# Work Days
# ===========================================================


@workdays.get(
    "/{work_day_id}", response_model=WorkDaysReadSchema, dependencies=[STAFF_READERS]
)
async def get_work_day_by_id(work_day: OwnedWorkDay):
    return work_day


@workdays.post(
    "/",
    response_model=WorkDaysReadSchema,
    status_code=status.HTTP_201_CREATED,
    dependencies=[STAFFING],
)
async def create_work_day(
    work_day_data: WorkDaysCreateSchema,
    session: SessionDependency,
    tenant: TenantDependency,
):
    await tenant.check((BranchEmployees, work_day_data.branchemployee_id))
    return await WorkDaysService.create(work_day_data, session)


@workdays.put(
    "/{work_day_id}", response_model=WorkDaysReadSchema, dependencies=[STAFFING]
)
async def update_work_day(
    work_day: OwnedWorkDay,
    work_day_data: WorkDaysUpdateSchema,
    session: SessionDependency,
):
    return await WorkDaysService.update(work_day.id, work_day_data, session)


@workdays.delete(
    "/{work_day_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[STAFFING]
)
async def delete_work_day(work_day: OwnedWorkDay, session: SessionDependency) -> None:
    await WorkDaysService.delete(work_day.id, session)


# ==================================================================
# Attendance
# ==================================================================


@attendances.get(
    "/{attendance_id}",
    response_model=AttendanceReadSchema,
    dependencies=[STAFF_READERS],
)
async def get_attendance_by_id(attendance: OwnedAttendance):
    return attendance


@attendances.post(
    "/",
    response_model=AttendanceReadSchema,
    status_code=status.HTTP_201_CREATED,
    dependencies=[STAFFING],
)
async def create_attendance(
    attendance_data: AttendanceCreateSchema,
    session: SessionDependency,
    tenant: TenantDependency,
):
    await tenant.check((BranchEmployees, attendance_data.branchemployee_id))
    return await AttendancService.create(attendance_data, session)


@attendances.put(
    "/{attendance_id}", response_model=AttendanceReadSchema, dependencies=[STAFFING]
)
async def update_attendance(
    attendance: OwnedAttendance,
    attendance_data: AttendanceUpdateSchema,
    session: SessionDependency,
):
    return await AttendancService.update(attendance.id, attendance_data, session)


@attendances.delete(
    "/{attendance_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[STAFFING],
)
async def delete_attendance(
    attendance: OwnedAttendance, session: SessionDependency
) -> None:
    await AttendancService.delete(attendance.id, session)
