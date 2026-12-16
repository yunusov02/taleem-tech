from typing import Annotated, Optional

from fastapi import APIRouter, Form, status

from apps.auth.dependencies import (
    ACCOUNTING,
    CASHIERS,
    CEO_ONLY,
    OFFICE,
    OFFICE_AND_TEACHERS,
    SALES,
    STAFF_READERS,
    allow,
)
from apps.auth.tenancy import OwnedBranch, TenantDependency
from apps.centre.models import Centre
from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.finance.schemas import InvoiceReadSchema
from apps.finance.service import InvoiceService
from apps.group.groups.schemas import GroupReadSchema, TimeTableSchema
from apps.group.groups.service import GroupService
from apps.hr.schemas import BranchEmployeeReadSchema
from apps.hr.service import BranchEmployeesService
from apps.marketing.schemas import LeadReadSchema
from apps.marketing.service import LeadService
from apps.payments.payment.schemas import PaymentReadSchema
from apps.payments.payment.service import PaymentService
from apps.room.schemas import RoomOnlyReadSchema
from apps.room.service import RoomService
from apps.student.schemas import StudentReadSchema
from apps.student.service import StudentService
from apps.types import (
    InvoiceTypes,
    LeadStatus,
    PaymentTypes,
    StudentType,
    UserTypes,
    WeekDays,
)
from apps.users.models import Users

from .models import Branch
from .schemas import BranchCreateSchema, BranchReadSchema, BranchUpdateSchema
from .service import BranchService

router = APIRouter()


@router.get("/", response_model=list[BranchReadSchema])
async def get_all_branches(
    session: SessionDependency,
    commons: CommonParametersDependency,
    tenant: TenantDependency,
):
    return await BranchService.get_all(session, commons, tenant.owns(Branch))


@router.get("/{branch_id}", response_model=BranchReadSchema)
async def get_branch_by_id(branch: OwnedBranch):
    return branch


@router.post(
    "/",
    response_model=BranchReadSchema,
    status_code=status.HTTP_201_CREATED,
    dependencies=[CEO_ONLY],
)
async def create_branch(
    branch_data: Annotated[BranchCreateSchema, Form()],
    session: SessionDependency,
    tenant: TenantDependency,
):
    await tenant.check((Centre, branch_data.centre_id), (Users, branch_data.manager_id))
    return await BranchService.create(branch_data, session)


@router.put(
    "/{branch_id}",
    response_model=BranchReadSchema,
    dependencies=[allow(UserTypes.CEO, UserTypes.ADMIN)],
)
async def update_branch(
    branch: OwnedBranch,
    branch_data: BranchUpdateSchema,
    session: SessionDependency,
    tenant: TenantDependency,
):
    await tenant.check((Users, branch_data.manager_id))
    return await BranchService.update(branch.id, branch_data, session)


@router.delete(
    "/{branch_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[CEO_ONLY]
)
async def delete_branch(branch: OwnedBranch, session: SessionDependency) -> None:
    await BranchService.delete(branch.id, session)


@router.get("/{branch_id}/rooms", response_model=list[RoomOnlyReadSchema])
async def get_branch_rooms(
    branch: OwnedBranch,
    session: SessionDependency,
    commons: CommonParametersDependency,
):
    return await RoomService.get_rooms_by_branch(branch.id, session, commons)


@router.get(
    "/{branch_id}/students",
    response_model=list[StudentReadSchema],
    dependencies=[OFFICE_AND_TEACHERS],
)
async def get_branch_students(
    branch: OwnedBranch,
    session: SessionDependency,
    commons: CommonParametersDependency,
    status: Optional[StudentType] = None,
):
    return await StudentService.get_students_by_branch(
        branch.id, session, commons, status
    )


@router.get(
    "/{branch_id}/groups",
    response_model=list[GroupReadSchema],
    dependencies=[OFFICE_AND_TEACHERS],
)
async def get_branch_groups(
    branch: OwnedBranch,
    session: SessionDependency,
    commons: CommonParametersDependency,
    week_days: Optional[WeekDays] = None,
):
    return await GroupService.get_groups_by_branch(
        branch.id, session, commons, week_days
    )


@router.get(
    "/{branch_id}/employees",
    response_model=list[BranchEmployeeReadSchema],
    dependencies=[STAFF_READERS],
)
async def get_branch_employees(
    branch: OwnedBranch,
    session: SessionDependency,
    commons: CommonParametersDependency,
    title: Optional[UserTypes] = None,
):
    return await BranchEmployeesService.get_employees_by_branch(
        branch.id, session, commons, title
    )


@router.get(
    "/{branch_id}/invoices",
    response_model=list[InvoiceReadSchema],
    dependencies=[ACCOUNTING],
)
async def get_branch_invoices(
    branch: OwnedBranch,
    session: SessionDependency,
    commons: CommonParametersDependency,
    invoice_type: Optional[InvoiceTypes] = None,
):
    return await InvoiceService.get_branch_invoices(
        branch.id, session, commons, invoice_type
    )


@router.get(
    "/{branch_id}/payments",
    response_model=list[PaymentReadSchema],
    dependencies=[CASHIERS],
)
async def get_branch_payments(
    branch: OwnedBranch,
    session: SessionDependency,
    commons: CommonParametersDependency,
    payment_type: Optional[PaymentTypes] = None,
):
    return await PaymentService.get_payments_by_branch(
        branch.id, session, commons, payment_type
    )


@router.get(
    "/{branch_id}/leads", response_model=list[LeadReadSchema], dependencies=[SALES]
)
async def get_branch_leads(
    branch: OwnedBranch,
    session: SessionDependency,
    commons: CommonParametersDependency,
    lead_status: Optional[LeadStatus] = None,
):
    return await LeadService.get_branch_leads(branch.id, session, commons, lead_status)


@router.get(
    "/{branch_id}/timetable",
    response_model=list[TimeTableSchema],
    dependencies=[OFFICE],
)
async def get_branch_timetable(
    branch: OwnedBranch, session: SessionDependency, day: Optional[WeekDays] = None
):
    return await GroupService.get_timetable(branch.id, session, day)
