import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, status
from sqlalchemy.orm import joinedload
from sqlmodel import select

from apps import clock
from apps.auth.models import Membership, MembershipBranch, MembershipRole
from apps.auth.permissions import Permission
from apps.auth.tenancy import EVERYBODY, TenantDependency, can, owned
from apps.crud import PageParameters, matches, paginate, save, soft_delete
from apps.errors import ApiError, ErrorCode, not_found
from apps.finance.payroll import check_unused
from apps.group.models import Group
from apps.hr import service
from apps.hr.models import SalaryRule, StaffAttendance, WorkHours
from apps.hr.schemas import (
    ColleagueRead,
    ExistingStaffInput,
    SalaryRuleInput,
    SalaryRuleRead,
    SalaryRuleUpdate,
    StaffAttendanceInput,
    StaffAttendanceRead,
    StaffInput,
    StaffPasswordInput,
    StaffRead,
    StaffUpdate,
    WorkHoursInput,
    WorkHoursRead,
)
from apps.schemas import Page
from apps.types import RoleCode, Weekday
from apps.users.models import User

staff = APIRouter()
colleagues = APIRouter()
salary_rules = APIRouter()
staff_attendance = APIRouter()

READ = can(Permission.STAFF_READ)
MANAGE = can(Permission.STAFF_MANAGE)
ACCOUNTS = can(Permission.ACCOUNTS_MANAGE)
PAYROLL_READ = can(Permission.PAYROLL_READ)
PAYROLL_MANAGE = can(Permission.PAYROLL_MANAGE)

OwnedStaff = Annotated[Membership, owned(Membership, "staff_id")]
DetailedStaff = Annotated[
    Membership, owned(Membership, "staff_id", *service.WITH_DETAILS)
]
OwnedRule = Annotated[
    SalaryRule, owned(SalaryRule, "salary_rule_id", joinedload(SalaryRule.group))
]


@colleagues.get("", response_model=list[ColleagueRead], dependencies=[EVERYBODY])
async def list_colleagues(tenant: TenantDependency):
    """Who works here now: to choose a teacher or who answers for a lead."""
    statement = (
        tenant.select(Membership)
        .join(User, User.id == Membership.user_id)
        .where(Membership.is_active)
        .options(*service.WITH_DETAILS)
        .order_by(User.first_name, User.last_name, Membership.id)
    )
    return [
        ColleagueRead(
            id=member.id,
            name=member.name,
            is_teacher=any(
                role.code is RoleCode.TEACHER or role.own_groups_only
                for role in member.roles
            ),
        )
        for member in await tenant.session.exec(statement)
    ]


@staff.get("", response_model=Page[StaffRead], dependencies=[READ])
async def list_staff(
    tenant: TenantDependency,
    page: PageParameters,
    role_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    is_active: bool | None = None,
):
    statement = (
        tenant.select(Membership)
        .join(User, User.id == Membership.user_id)
        .where(
            *matches(
                page.q,
                User.first_name + " " + User.last_name,
                User.last_name + " " + User.first_name,
                User.phone_number,
            )
        )
        .options(*service.WITH_DETAILS)
    )
    if role_id is not None:
        holders = select(MembershipRole.membership_id).where(
            MembershipRole.role_id == role_id
        )
        statement = statement.where(Membership.id.in_(holders))
    if branch_id is not None:
        there = select(MembershipBranch.membership_id).where(
            MembershipBranch.branch_id == branch_id
        )
        statement = statement.where(Membership.all_branches | Membership.id.in_(there))
    if is_active is not None:
        statement = statement.where(Membership.is_active == is_active)
    result = await paginate(
        tenant.session, statement, page, User.first_name, User.last_name, Membership.id
    )
    return {**result, "items": await service.read_staff(tenant, result["items"])}


@staff.post(
    "",
    response_model=StaffRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[ACCOUNTS],
)
async def create_staff(data: StaffInput, tenant: TenantDependency):
    member = await service.create_staff(tenant, data)
    return await service.get_detail(tenant, member.id)


@staff.post(
    "/existing",
    response_model=StaffRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[ACCOUNTS],
)
async def add_existing_account(data: ExistingStaffInput, tenant: TenantDependency):
    """For somebody who already has an account: they keep their password."""
    member = await service.add_existing(tenant, data)
    return await service.get_detail(tenant, member.id)


@staff.get("/{staff_id}", response_model=StaffRead, dependencies=[READ])
async def get_staff(member: OwnedStaff, tenant: TenantDependency):
    return await service.get_detail(tenant, member.id)


@staff.put(
    "/{staff_id}/password",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[ACCOUNTS],
)
async def reset_password(
    member: DetailedStaff, data: StaffPasswordInput, tenant: TenantDependency
) -> None:
    """A new password for somebody who forgot theirs. It ends their sessions."""
    await service.reset_password(tenant, member, data.password)


@staff.patch("/{staff_id}", response_model=StaffRead, dependencies=[ACCOUNTS])
async def update_staff(
    member: DetailedStaff, data: StaffUpdate, tenant: TenantDependency
):
    await service.update_staff(tenant, member, data)
    return await service.get_detail(tenant, member.id)


@staff.delete(
    "/{staff_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[ACCOUNTS]
)
async def delete_staff(member: DetailedStaff, tenant: TenantDependency) -> None:
    await service.delete_staff(tenant, member)


# --- salary rules ---------------------------------------------------------


@staff.get(
    "/{staff_id}/salary-rules",
    response_model=list[SalaryRuleRead],
    dependencies=[PAYROLL_READ],
)
async def list_salary_rules(member: OwnedStaff, tenant: TenantDependency):
    statement = (
        select(SalaryRule)
        .where(SalaryRule.membership_id == member.id)
        .options(joinedload(SalaryRule.group))
        .order_by(SalaryRule.valid_from.desc(), SalaryRule.created_at.desc())
    )
    return (await tenant.session.exec(statement)).all()


@staff.post(
    "/{staff_id}/salary-rules",
    response_model=SalaryRuleRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[PAYROLL_MANAGE],
)
async def add_salary_rule(
    member: OwnedStaff, data: SalaryRuleInput, tenant: TenantDependency
):
    await tenant.check((Group, data.group_id))
    rule = SalaryRule(
        **data.model_dump(exclude={"valid_from"}),
        valid_from=data.valid_from or clock.today(),
        membership_id=member.id,
    )
    if rule.valid_to is not None and rule.valid_to < rule.valid_from:
        raise ApiError(ErrorCode.WRONG_DATES)
    await save(tenant.session, rule)
    return await tenant.get(
        SalaryRule, rule.id, joinedload(SalaryRule.group), fresh=True
    )


@salary_rules.patch(
    "/{salary_rule_id}", response_model=SalaryRuleRead, dependencies=[PAYROLL_MANAGE]
)
async def end_salary_rule(
    rule: OwnedRule, data: SalaryRuleUpdate, tenant: TenantDependency
):
    """A rule is ended and replaced, not edited: past months keep their numbers."""
    if data.valid_to is not None and data.valid_to < rule.valid_from:
        raise ApiError(ErrorCode.WRONG_DATES)
    rule.valid_to = data.valid_to
    await save(tenant.session, rule)
    return rule


@salary_rules.delete(
    "/{salary_rule_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[PAYROLL_MANAGE],
)
async def delete_salary_rule(rule: OwnedRule, tenant: TenantDependency) -> None:
    """Only one that nobody was paid by: the others are ended."""
    await check_unused(tenant, rule)
    await soft_delete(tenant.session, rule)


# --- working time ---------------------------------------------------------


async def _work_hours(tenant: TenantDependency, member: Membership) -> list[WorkHours]:
    statement = select(WorkHours).where(WorkHours.membership_id == member.id)
    rows = (await tenant.session.exec(statement)).all()
    return sorted(rows, key=lambda row: list(Weekday).index(row.weekday))


@staff.get(
    "/{staff_id}/work-hours", response_model=list[WorkHoursRead], dependencies=[READ]
)
async def get_work_hours(member: OwnedStaff, tenant: TenantDependency):
    return await _work_hours(tenant, member)


@staff.put(
    "/{staff_id}/work-hours", response_model=list[WorkHoursRead], dependencies=[MANAGE]
)
async def set_work_hours(
    member: OwnedStaff, data: WorkHoursInput, tenant: TenantDependency
):
    await service.set_work_hours(tenant, member.id, data.days)
    return await _work_hours(tenant, member)


@staff_attendance.get("", response_model=Page[StaffAttendanceRead], dependencies=[READ])
async def list_staff_attendance(
    tenant: TenantDependency,
    page: PageParameters,
    staff_id: uuid.UUID | None = None,
    day_from: date | None = None,
    day_to: date | None = None,
):
    colleagues = select(Membership.id).where(*tenant.visible(Membership))
    statement = select(StaffAttendance).where(
        StaffAttendance.membership_id.in_(colleagues)
    )
    if staff_id is not None:
        statement = statement.where(StaffAttendance.membership_id == staff_id)
    if day_from is not None:
        statement = statement.where(StaffAttendance.day >= day_from)
    if day_to is not None:
        statement = statement.where(StaffAttendance.day <= day_to)
    return await paginate(
        tenant.session, statement, page, StaffAttendance.day.desc(), StaffAttendance.id
    )


@staff.put(
    "/{staff_id}/attendance/{day}",
    response_model=StaffAttendanceRead,
    dependencies=[MANAGE],
)
async def set_staff_attendance(
    member: OwnedStaff, day: date, data: StaffAttendanceInput, tenant: TenantDependency
):
    """One row per day: sending it again corrects it."""
    return await service.set_attendance(tenant, member.id, day, data)


@staff.delete(
    "/{staff_id}/attendance/{day}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[MANAGE],
)
async def delete_staff_attendance(
    member: OwnedStaff, day: date, tenant: TenantDependency
) -> None:
    statement = select(StaffAttendance).where(
        StaffAttendance.membership_id == member.id, StaffAttendance.day == day
    )
    row = (await tenant.session.exec(statement)).first()
    if row is None:
        raise not_found("Attendance")
    await tenant.session.delete(row)
    await save(tenant.session)
