from fastapi import APIRouter, HTTPException, status

from src.apps.finance.schemas import SalaryDetailSchema
from src.apps.finance.service import SalaryService
from src.core.dependencies import CommonParametersDependency, SessionDependency
from src.core.errors import ResourceNotFound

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
    "/", response_model=BranchEmployeeReadSchema, status_code=status.HTTP_201_CREATED
)
async def create_branch_employee(
    branch_employee_data: BranchEmployeeCreateSchema, session: SessionDependency
) -> BranchEmployeeReadSchema | None:

    branch_employee = await BranchEmployeesService.create(branch_employee_data, session)

    if branch_employee is None:
        ResourceNotFound("Branch Employee")

    return branch_employee


@branchemployees.put(
    "/{branch_employee_id}",
    response_model=BranchEmployeeReadSchema,
    status_code=status.HTTP_200_OK,
)
async def update_branch_employee(
    branch_employee_id: str,
    branch_employee_data: BranchEmployeeUpdateSchema,
    session: SessionDependency,
) -> BranchEmployeeReadSchema | None:

    branch_employee = await BranchEmployeesService.update(
        branch_employee_id, branch_employee_data, session
    )

    if branch_employee is None:
        ResourceNotFound("Branch Employee")

    return branch_employee


@branchemployees.delete("/{branch_employee_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_branch_employee(
    branch_employee_id: str, session: SessionDependency
) -> None:

    branch_employee = await BranchEmployeesService.delete(branch_employee_id, session)

    if branch_employee:
        ResourceNotFound("Branch Employee")


@branchemployees.get("/{branch_employee_id}", response_model=BranchEmployeeDetailSchema)
async def get_branch_employee_by_id(
    branch_employee_id: str, session: SessionDependency
) -> BranchEmployeeDetailSchema | None:

    branch_employee = await BranchEmployeesService.get_by_id(
        branch_employee_id, session
    )

    if branch_employee is None:
        ResourceNotFound("Branch Employee")

    # work_days = await WorkDaysService.employee_work_days(branch_employee_id, session)

    response: BranchEmployeeDetailSchema = BranchEmployeeDetailSchema(
        **branch_employee.model_dump(),
        employee=branch_employee.employee,
        branch=branch_employee.branch,
        # workdays=[WorkDaysReadSchema.model_validate(work) for work in work_days]
    )

    return response


@branchemployees.get(
    "/{branch_employee_id}/work_days", response_model=list[WorkDaysReadSchema]
)
async def get_employee_work_days(
    branch_employee_id: str, session: SessionDependency
) -> list[WorkDaysReadSchema] | None:

    work_days = await WorkDaysService.employee_work_days(branch_employee_id, session)

    return work_days


@branchemployees.get(
    "/{branch_employee_id}/attendance", response_model=list[AttendanceReadSchema]
)
async def get_employee_attendance(
    branch_employee_id: str, session: SessionDependency
) -> list[AttendanceReadSchema] | None:

    attendances = await AttendancService.employee_attendance(
        branch_employee_id, session
    )

    return attendances


@branchemployees.get("/{branch_employee_id}/salaries")
async def get_employee_salary(
    branch_employee_id: str, session: SessionDependency
) -> list[SalaryDetailSchema] | None:

    salaries = await SalaryService.get_salaries_by_branch_employee(
        branch_employee_id, session
    )

    return salaries


# ===========================================================
# Work Days
# ===========================================================


# @workdays.get("/", response_model=list[WorkDaysReadSchema])
# async def get_all_work_days(
#     session: SessionDependency, commons: CommonParametersDependency
# ) -> list[WorkDaysReadSchema] | None:

#     work_days = await WorkDaysService.get_all(session, commons)

#     return work_days


@workdays.get("/{work_day_id}", response_model=WorkDaysReadSchema)
async def get_work_day_by_id(
    work_day_id: str, session: SessionDependency
) -> WorkDaysReadSchema | None:

    work_day = await WorkDaysService.get_by_id(work_day_id, session)

    if work_day is None:
        ResourceNotFound("WorkDay")

    return work_day


@workdays.post(
    "/", response_model=WorkDaysReadSchema, status_code=status.HTTP_201_CREATED
)
async def create_work_day(
    work_day_data: WorkDaysCreateSchema, session: SessionDependency
) -> WorkDaysReadSchema | None:

    work_day = await WorkDaysService.create(work_day_data, session)

    if work_day is None:
        ResourceNotFound("WorkDay")

    return work_day


@workdays.put(
    "/{work_day_id}", response_model=WorkDaysReadSchema, status_code=status.HTTP_200_OK
)
async def update_work_day(
    work_day_id: str, work_day_data: WorkDaysUpdateSchema, session: SessionDependency
) -> WorkDaysReadSchema | None:

    work_day = await WorkDaysService.update(work_day_id, work_day_data, session)

    if work_day is None:
        ResourceNotFound("WorkDay")

    return work_day


@workdays.delete("/{work_day_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_work_day(work_day_id: str, session: SessionDependency) -> None:

    work_day = await WorkDaysService.delete(work_day_id, session)

    if work_day:
        ResourceNotFound("WOrkDay")


# ==================================================================
# Attendance
# ==================================================================


# @attendances.get("/", response_model=list[AttendanceReadSchema])
# async def get_all_attendance(
#     session: SessionDependency, commons: CommonParametersDependency
# ) -> list[AttendanceReadSchema] | None:

#     all_attendances = await AttendancService.get_all(session, commons)

#     return all_attendances


@attendances.get("/{attendance_id}", response_model=AttendanceReadSchema)
async def get_attendance_by_id(
    attendance_id: str, session: SessionDependency
) -> AttendanceReadSchema | None:

    attendance = await AttendancService.get_by_id(attendance_id, session)

    if attendance is None:
        ResourceNotFound("Attendance")

    return attendance


@attendances.post(
    "/", response_model=AttendanceReadSchema, status_code=status.HTTP_201_CREATED
)
async def create_attendance(
    attendance_data: AttendanceCreateSchema, session: SessionDependency
) -> AttendanceReadSchema | None:

    attendance = await AttendancService.create(attendance_data, session)

    if attendance is None:
        ResourceNotFound("Attendance")

    return attendance


@attendances.put(
    "/{attendance_id}",
    response_model=AttendanceReadSchema,
    status_code=status.HTTP_200_OK,
)
async def update_attendance(
    attendance_id: str,
    attendance_data: AttendanceUpdateSchema,
    session: SessionDependency,
) -> AttendanceReadSchema | None:

    attendance = await AttendancService.update(attendance_id, attendance_data, session)

    if attendance is None:
        ResourceNotFound("Attendance")

    return attendance


@attendances.delete("/{attendance_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_attendance(attendance_id: str, session: SessionDependency) -> None:

    attendance = await AttendancService.delete(attendance_id, session)

    if attendance:
        ResourceNotFound("Attendance")
