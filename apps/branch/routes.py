from typing import List
from fastapi import APIRouter, status

from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.finance.schemas import InvoiceReadSchema
from apps.finance.service import InvoiceService
from apps.group.groups.schemas import GroupDetailSchema, GroupReadSchema, GroupTimeTableSchema
from apps.group.groups.service import GroupService
from apps.hr.schemas import BranchEmployeeReadSchema
from apps.hr.service import BranchEmployeesService
from apps.types import WeekDays

from .models import Branch
from .service import BranchService

from .schemas import BranchCreateSchema, BranchReadSchema, BranchUpdateSchema

from apps.room.schemas import RoomOnlyReadSchema, RoomReadSchema
from apps.room.service import RoomService

from apps.student.schemas import StudentReadSchema
from apps.student.service import StudentService

from apps.errors import ResourceNotFound

router = APIRouter()


@router.get("/", response_model=List[BranchReadSchema])
async def get_all_branches(
    session: SessionDependency, commons: CommonParametersDependency
) -> List[BranchReadSchema] | None:

    branchs = await BranchService.get_all(session, commons)

    return branchs


@router.get("/{branch_id}", response_model=BranchReadSchema)
async def get_branch_by_id(
    branch_id: str, session: SessionDependency
) -> BranchReadSchema | dict:

    branch = await BranchService.get_by_id(branch_id, session)

    if branch is None:
        raise ResourceNotFound("Branch")

    return branch


@router.post("/", response_model=BranchReadSchema, status_code=status.HTTP_201_CREATED)
async def create_branch(
    branch_data: BranchCreateSchema, session: SessionDependency
) -> BranchReadSchema | dict:

    new_branch = await BranchService.create(branch_data, session)

    return new_branch


@router.put("/{branch_id}", response_model=BranchReadSchema)
async def update_branch(
    branch_id: str, branch_data: BranchUpdateSchema, session: SessionDependency
) -> BranchReadSchema | dict:

    updated_branch = await BranchService.update(branch_id, branch_data, session)

    if updated_branch is None:
        raise ResourceNotFound("Branch")

    return updated_branch


@router.delete("/{branch_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_branch(branch_id: str, session: SessionDependency):
    branch_to_delete = await BranchService.delete(branch_id, session)

    if branch_to_delete is None:
        raise ResourceNotFound("Branch")


@router.get("/{branch_id}/rooms", response_model=List[RoomOnlyReadSchema])
async def get_branch_rooms(
    branch_id: str, session: SessionDependency, commons: CommonParametersDependency
) -> List[RoomOnlyReadSchema] | None:

    rooms = await RoomService.get_rooms_by_branch(branch_id, session, commons)
    return rooms


@router.get("/{branch_id}/students", response_model=List[StudentReadSchema])
async def get_branch_students(
    branch_id: str, session: SessionDependency, commons: CommonParametersDependency
) -> List[StudentReadSchema] | None:

    students = await StudentService.get_students_by_branch(branch_id, session, commons)
    return students


@router.get('/{branch_id}/groups', response_model=list[GroupReadSchema])
async def get_branch_groups(
    branch_id: str,
    session: SessionDependency,
    commons: CommonParametersDependency,
) -> List[GroupReadSchema] | None:
    
    groups = await GroupService.get_groups_by_branch(branch_id, session, commons)

    return groups


@router.get("/{branch_id}/employees", response_model=list[BranchEmployeeReadSchema])
async def get_branch_employees(
    branch_id: str,
    session: SessionDependency,
    commons: CommonParametersDependency
) -> list[BranchEmployeeReadSchema]:
    
    branch_employees = await BranchEmployeesService.get_employees_by_branch(branch_id, session, commons)

    return branch_employees


@router.get('/{branch_id}/invoices', response_model=list[InvoiceReadSchema])
async def get_branch_invoices(
    branch_id: str,
    session: SessionDependency,
    commons: CommonParametersDependency
) -> list[InvoiceReadSchema] | None:

    invoices = await InvoiceService.get_branch_invoices(branch_id, session, commons)

    return invoices


@router.get("/{branch_id}/", response_model=list[GroupTimeTableSchema])
async def get_branch_timetable(
    branch_id: str,
    day: WeekDays,
    session: SessionDependency
) -> list[GroupTimeTableSchema] | None: 
    
    groups = await GroupService.get_timetable(branch_id, day, session)

    timetable = [
        GroupTimeTableSchema.model_validate(
            {
                'name': group.name,
                'teacher': group.teacher,
                'start_time': time.start_time,
                'end_time': time.end_time
            }
        ) 
        for group in groups
        for time in group.times
        if time.week_days == day.number
    ]

    return timetable

