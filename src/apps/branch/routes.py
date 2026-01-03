from datetime import date
from typing import Annotated, List, Optional

from fastapi import APIRouter, Depends, Form, status

from src.apps.auth.dependencies import RoleChecker
from src.apps.branch.utils import verify_branch
from src.apps.finance.schemas import InvoiceReadSchema
from src.apps.finance.service import InvoiceService
from src.apps.group.groups.schemas import (
    GroupDetailSchema,
    GroupReadSchema,
    GroupTimeTableSchema,
    TimeTableSchema,
)
from src.apps.group.groups.service import GroupService
from src.apps.hr.schemas import BranchEmployeeReadSchema
from src.apps.hr.service import BranchEmployeesService
from src.apps.marketing.schemas import LeadReadSchema
from src.apps.marketing.service import LeadService
from src.apps.payments.payment.schemas import PaymentReadSchema
from src.apps.payments.payment.service import PaymentService
from src.apps.room.schemas import RoomOnlyReadSchema, RoomReadSchema
from src.apps.room.service import RoomService
from src.apps.student.schemas import StudentReadSchema
from src.apps.student.service import StudentService
from src.core.dependencies import CommonParametersDependency, SessionDependency
from src.core.errors import ResourceNotFound
from src.core.types import (
    InvoiceTypes,
    LeadStatus,
    PaymentTypes,
    StudentType,
    UserTypes,
    WeekDays,
)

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


@router.get(
    "/{branch_id}",
    response_model=BranchReadSchema,
    dependencies=[Depends(RoleChecker(None))],
)
async def get_branch_by_id(
    # branch_id: str,
    branch_id: Annotated[str, Depends(verify_branch)],
    session: SessionDependency,
) -> BranchReadSchema | dict:

    branch = await BranchService.get_by_id(branch_id, session)

    if branch is None:
        raise ResourceNotFound("Branch")

    return branch


@router.post(
    "/",
    response_model=BranchReadSchema,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(RoleChecker([UserTypes.CEO]))],
)
async def create_branch(
    branch_data: Annotated[BranchCreateSchema, Form()], session: SessionDependency
) -> BranchReadSchema | dict:

    new_branch = await BranchService.create(branch_data, session)

    return new_branch


@router.put(
    "/{branch_id}",
    response_model=BranchReadSchema,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(RoleChecker([UserTypes.ADMIN, UserTypes.CEO]))],
)
async def update_branch(
    branch_id: Annotated[str, Depends(verify_branch)],
    branch_data: BranchUpdateSchema,
    session: SessionDependency,
) -> BranchReadSchema | dict:

    updated_branch = await BranchService.update(branch_id, branch_data, session)

    if updated_branch is None:
        raise ResourceNotFound("Branch")

    return updated_branch


@router.delete(
    "/{branch_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(RoleChecker([UserTypes.CEO]))],
)
async def delete_branch(
    branch_id: Annotated[str, Depends(verify_branch)], session: SessionDependency
):
    branch_to_delete = await BranchService.delete(branch_id, session)

    if branch_to_delete is None:
        raise ResourceNotFound("Branch")


@router.get(
    "/{branch_id}/rooms",
    response_model=List[RoomOnlyReadSchema],
    dependencies=[Depends(RoleChecker(None))],
)
async def get_branch_rooms(
    branch_id: Annotated[str, Depends(verify_branch)],
    session: SessionDependency,
    commons: CommonParametersDependency,
) -> List[RoomOnlyReadSchema] | None:

    rooms = await RoomService.get_rooms_by_branch(branch_id, session, commons)

    if rooms is None:
        ResourceNotFound("Room")

    return rooms


@router.get(
    "/{branch_id}/students",
    response_model=List[StudentReadSchema],
    dependencies=[
        Depends(
            RoleChecker(
                [UserTypes.ADMIN, UserTypes.CEO, UserTypes.TEACHER, UserTypes.MANAGER]
            )
        )
    ],
)
async def get_branch_students(
    branch_id: Annotated[str, Depends(verify_branch)],
    session: SessionDependency,
    commons: CommonParametersDependency,
    status: Optional[StudentType] = None,
) -> List[StudentReadSchema] | None:

    students = await StudentService.get_students_by_branch(
        branch_id, session, commons, status
    )

    if students is None:
        ResourceNotFound("Students")

    return students


@router.get(
    "/{branch_id}/groups",
    response_model=list[GroupReadSchema],
    dependencies=[
        Depends(
            RoleChecker(
                [UserTypes.ADMIN, UserTypes.CEO, UserTypes.TEACHER, UserTypes.MANAGER]
            )
        )
    ],
)
async def get_branch_groups(
    branch_id: Annotated[str, Depends(verify_branch)],
    session: SessionDependency,
    commons: CommonParametersDependency,
    week_days: Optional[WeekDays] = None,
) -> List[GroupReadSchema] | None:

    groups = await GroupService.get_groups_by_branch(
        branch_id, session, commons, week_days
    )

    if groups is None:
        ResourceNotFound("Groups")

    return groups


@router.get(
    "/{branch_id}/employees",
    response_model=list[BranchEmployeeReadSchema],
    dependencies=[
        Depends(
            RoleChecker(
                [UserTypes.CEO, UserTypes.MANAGER, UserTypes.HR, UserTypes.FINANCE]
            )
        )
    ],
)
async def get_branch_employees(
    branch_id: Annotated[str, Depends(verify_branch)],
    session: SessionDependency,
    commons: CommonParametersDependency,
    title: Optional[UserTypes] = None,
) -> list[BranchEmployeeReadSchema]:

    branch_employees = await BranchEmployeesService.get_employees_by_branch(
        branch_id, session, commons, title
    )

    if branch_employees is None:
        ResourceNotFound("Branch Employees")

    return branch_employees


@router.get(
    "/{branch_id}/invoices",
    response_model=list[InvoiceReadSchema],
    dependencies=[
        Depends(RoleChecker([UserTypes.MANAGER, UserTypes.CEO, UserTypes.FINANCE]))
    ],
)
async def get_branch_invoices(
    branch_id: Annotated[str, Depends(verify_branch)],
    session: SessionDependency,
    commons: CommonParametersDependency,
    invoice_type: Optional[InvoiceTypes] = None,
) -> list[InvoiceReadSchema] | None:

    invoices = await InvoiceService.get_branch_invoices(
        branch_id, session, commons, invoice_type
    )

    if invoices is None:
        ResourceNotFound("Invoices")

    return invoices


@router.get(
    "/{branch_id}/payments",
    response_model=list[PaymentReadSchema],
    dependencies=[
        Depends(
            RoleChecker(
                [UserTypes.CEO, UserTypes.ADMIN, UserTypes.MANAGER, UserTypes.FINANCE]
            )
        )
    ],
)
async def get_branch_payments(
    branch_id: Annotated[str, Depends(verify_branch)],
    session: SessionDependency,
    commons: CommonParametersDependency,
    payment_type: Optional[PaymentTypes] = None,
) -> list[PaymentReadSchema] | None:

    payments = await PaymentService.get_payments_by_branch(
        branch_id, session, commons, payment_type
    )

    if payments is None:
        raise ResourceNotFound("Payments")

    return payments


@router.get(
    "{branch_id}/leads",
    response_model=list[LeadReadSchema],
    dependencies=[
        Depends(
            RoleChecker(
                [UserTypes.CEO, UserTypes.ADMIN, UserTypes.MANAGER, UserTypes.MARKETING]
            )
        )
    ],
)
async def get_branch_leads(
    branch_id: str,
    session: SessionDependency,
    commons: CommonParametersDependency,
    lead_status: Optional[LeadStatus] = None,
) -> list[LeadReadSchema] | None:

    leads = await LeadService.get_branch_leads(branch_id, session, commons, lead_status)

    if leads is None:
        raise ResourceNotFound("Leads")

    return leads


@router.get(
    "/{branch_id}/timetable",
    response_model=list[TimeTableSchema],
    dependencies=[
        Depends(RoleChecker([UserTypes.ADMIN, UserTypes.CEO, UserTypes.MANAGER]))
    ],
)
async def get_branch_timetable(
    branch_id: str, session: SessionDependency, day: Optional[WeekDays] = None
) -> list[TimeTableSchema] | None:

    timetable = await GroupService.get_timetable(branch_id, session, day)

    if timetable is None:
        ResourceNotFound("TimeTable")

    return timetable
