from datetime import date
from typing import List, Optional
from fastapi import APIRouter, status

from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.errors import ResourceNotFound
from apps.types import InvoiceTypes, LeadStatus, PaymentTypes, UserTypes, WeekDays


from apps.finance.schemas import InvoiceReadSchema
from apps.finance.service import InvoiceService

from apps.group.groups.schemas import (
    GroupDetailSchema, 
    GroupReadSchema,
    GroupTimeTableSchema,
    TimeTableSchema
)
from apps.group.groups.service import GroupService

from apps.hr.schemas import BranchEmployeeReadSchema
from apps.hr.service import BranchEmployeesService

from apps.marketing.schemas import LeadReadSchema
from apps.marketing.service import LeadService

from apps.payments.payment.schemas import PaymentReadSchema
from apps.payments.payment.service import PaymentService

from apps.room.schemas import RoomOnlyReadSchema, RoomReadSchema
from apps.room.service import RoomService

from apps.student.schemas import StudentReadSchema
from apps.student.service import StudentService

from .models import Branch
from .schemas import BranchCreateSchema, BranchReadSchema, BranchUpdateSchema
from .service import BranchService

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

    if rooms is None:
        ResourceNotFound("Room")

    return rooms


@router.get("/{branch_id}/students", response_model=List[StudentReadSchema])
async def get_branch_students(
    branch_id: str, session: SessionDependency, commons: CommonParametersDependency
) -> List[StudentReadSchema] | None:

    students = await StudentService.get_students_by_branch(branch_id, session, commons)
    
    if students is None:
        ResourceNotFound("Students")

    return students


@router.get('/{branch_id}/groups', response_model=list[GroupReadSchema])
async def get_branch_groups(
    branch_id: str,
    session: SessionDependency,
    commons: CommonParametersDependency,
    week_days: Optional[WeekDays] = None
) -> List[GroupReadSchema] | None:
    
    groups = await GroupService.get_groups_by_branch(branch_id, session, commons, week_days)

    if groups is None:
        ResourceNotFound("Groups")

    return groups


@router.get("/{branch_id}/employees", response_model=list[BranchEmployeeReadSchema])
async def get_branch_employees(
    branch_id: str,
    session: SessionDependency,
    commons: CommonParametersDependency,
    title: Optional[UserTypes] = None
) -> list[BranchEmployeeReadSchema]:
    
    branch_employees = await BranchEmployeesService.get_employees_by_branch(branch_id, session, commons, title)

    if branch_employees is None:
        ResourceNotFound("Branch Employees")

    return branch_employees


@router.get('/{branch_id}/invoices', response_model=list[InvoiceReadSchema])
async def get_branch_invoices(
    branch_id: str,
    session: SessionDependency,
    commons: CommonParametersDependency,
    invoice_type: Optional[InvoiceTypes] = None
) -> list[InvoiceReadSchema] | None:

    invoices = await InvoiceService.get_branch_invoices(branch_id, session, commons, invoice_type)

    if invoices is None:
        ResourceNotFound("Invoices")

    return invoices


@router.get("/{centre_id}/payments", response_model=list[PaymentReadSchema])
async def get_branch_payments(
    branch_id: str,
    session: SessionDependency,
    commons: CommonParametersDependency,
    payment_type: Optional[PaymentTypes] = None
) -> list[PaymentReadSchema] | None:
    
    payments = await PaymentService.get_payments_by_branch(branch_id, session, commons, payment_type)

    if payments is None:
        raise ResourceNotFound("Payments")
    
    return payments


@router.get("{branch_id}/leads", response_model=list[LeadReadSchema])
async def get_branch_leads(
    branch_id: str,
    session: SessionDependency,
    commons: CommonParametersDependency,
    lead_status: Optional[LeadStatus] = None
) -> list[LeadReadSchema] | None:
    
    leads = await LeadService.get_branch_leads(branch_id, session, commons, lead_status)

    if leads is None:
        raise ResourceNotFound("Leads")
    
    return leads


@router.get("/{branch_id}/timetable", response_model=list[TimeTableSchema])
async def get_branch_timetable(
    branch_id: str,
    session: SessionDependency,
    day: Optional[WeekDays] = None
) -> list[TimeTableSchema] | None: 

    timetable = await GroupService.get_timetable(branch_id, session, day)

    if timetable is None:
        ResourceNotFound("TimeTable")

    return timetable

