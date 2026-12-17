import uuid
from collections.abc import Iterable
from datetime import date

from sqlalchemy.orm import joinedload, selectinload
from sqlmodel import delete, func, select

from apps import clock
from apps.audit.recorder import record
from apps.auth.models import Membership, MembershipBranch, MembershipRole, Role
from apps.auth.permissions import SENSITIVE
from apps.auth.security import hash_password, set_password
from apps.auth.tenancy import Tenant
from apps.branch.models import Branch
from apps.crud import save
from apps.db.session import AsyncSessionLocal
from apps.errors import ApiError, ErrorCode, not_found
from apps.group.models import Group, GroupTeacher
from apps.group.schedule import RUNNING
from apps.hr.models import StaffAttendance, WorkHours
from apps.hr.schemas import (
    ExistingStaffInput,
    ImportedStaffInput,
    StaffAttendanceInput,
    StaffInput,
    StaffRead,
    StaffUpdate,
    WorkHoursRow,
)
from apps.schemas import Reference
from apps.types import AuditAction, RoleCode
from apps.users.models import User

PERSONAL = {"first_name", "last_name", "phone_number", "username", "email"}
WITH_DETAILS = (joinedload(Membership.user), selectinload(Membership.roles))


async def read_staff(tenant: Tenant, members: list[Membership]) -> list[StaffRead]:
    """Needs WITH_DETAILS."""
    branches: dict[uuid.UUID, list[uuid.UUID]] = {member.id: [] for member in members}
    links = await tenant.session.exec(
        select(MembershipBranch).where(MembershipBranch.membership_id.in_(branches))
    )
    for link in links:
        branches[link.membership_id].append(link.branch_id)
    return [
        StaffRead(
            id=member.id,
            user_id=member.user.id,
            **member.user.model_dump(include=PERSONAL),
            roles=[Reference.model_validate(role) for role in member.roles],
            branch_ids=None if member.all_branches else branches[member.id],
            is_active=member.is_active,
            hired_on=member.hired_on,
            left_on=member.left_on,
        )
        for member in members
    ]


async def get_detail(tenant: Tenant, staff_id: uuid.UUID) -> StaffRead:
    member = await tenant.get(Membership, staff_id, *WITH_DETAILS, fresh=True)
    return (await read_staff(tenant, [member]))[0]


# --- who may change whom --------------------------------------------------


def _check_power(tenant: Tenant, roles: list[Role]) -> None:
    """Nobody can hand out, or take over, more power than they have themselves."""
    for role in roles:
        if role.code is RoleCode.CEO:
            raise ApiError(ErrorCode.DIRECTOR_PROTECTED)
        sensitive = {p.value for p in SENSITIVE} & set(role.permissions)
        if not sensitive <= tenant.permissions:
            raise ApiError(ErrorCode.ROLE_ABOVE_YOURS, role=role.name)


async def _get_roles(tenant: Tenant, role_ids: list[uuid.UUID]) -> list[Role]:
    statement = select(Role).where(Role.id.in_(role_ids))
    roles = (await tenant.session.exec(statement)).all()
    if len(roles) != len(set(role_ids)):
        raise not_found("Role")
    _check_power(tenant, roles)
    return roles


async def _set_roles(
    tenant: Tenant, member: Membership, old: list[Role], new: list[Role]
) -> None:
    await tenant.session.exec(
        delete(MembershipRole).where(MembershipRole.membership_id == member.id)
    )
    tenant.session.add_all(
        MembershipRole(membership_id=member.id, role_id=role.id) for role in new
    )
    record(
        tenant.session,
        member,
        AuditAction.UPDATE,
        {"roles": sorted(role.name for role in old)},
        {"roles": sorted(role.name for role in new)},
    )


async def _set_branches(
    tenant: Tenant, member: Membership, branch_ids: list[uuid.UUID] | None
) -> None:
    if branch_ids is None and tenant.branch_ids is not None:
        raise ApiError(ErrorCode.ONLY_OWN_BRANCHES)
    if branch_ids is not None:
        if not branch_ids:
            raise ApiError(ErrorCode.NO_BRANCH_CHOSEN)
        await tenant.check(*((Branch, branch_id) for branch_id in branch_ids))
    removed = await tenant.session.exec(
        delete(MembershipBranch)
        .where(MembershipBranch.membership_id == member.id)
        .returning(MembershipBranch.branch_id)
    )
    record(
        tenant.session,
        member,
        AuditAction.UPDATE,
        {"branches": sorted(map(str, removed.scalars()))},
        {"branches": sorted(map(str, set(branch_ids or [])))},
    )
    member.all_branches = branch_ids is None
    tenant.session.add_all(
        MembershipBranch(membership_id=member.id, branch_id=branch_id)
        for branch_id in set(branch_ids or [])
    )


# --- staff ----------------------------------------------------------------


async def _hire(
    tenant: Tenant,
    user_id: uuid.UUID,
    data: StaffInput | ExistingStaffInput,
    *,
    commit: bool = True,
) -> Membership:
    roles = await _get_roles(tenant, data.role_ids)
    member = Membership(user_id=user_id, hired_on=data.hired_on or clock.today())
    await save(tenant.session, member, commit=False)
    await _set_roles(tenant, member, [], roles)
    await _set_branches(tenant, member, data.branch_ids)
    await save(tenant.session, commit=commit)
    return member


async def create_staff(tenant: Tenant, data: StaffInput) -> Membership:
    user = User(
        **data.model_dump(include=PERSONAL),
        password_hash=hash_password(data.password) if data.password else None,
    )
    await save(tenant.session, user, commit=False)
    return await _hire(tenant, user.id, data)


async def find_accounts(phone_numbers: Iterable[str]) -> dict[str, uuid.UUID]:
    """Also those of other centres, which the session of this one cannot see."""
    async with AsyncSessionLocal() as everywhere:
        statement = select(User.phone_number, User.id).where(
            User.phone_number.in_(phone_numbers)
        )
        return dict((await everywhere.exec(statement)).all())


async def add_existing(tenant: Tenant, data: ExistingStaffInput) -> Membership:
    accounts = await find_accounts([data.phone_number])
    if not accounts:
        raise not_found("Account")
    return await _hire(tenant, accounts[data.phone_number], data)


async def import_staff(
    tenant: Tenant, data: ImportedStaffInput, user_id: uuid.UUID | None
) -> Membership:
    """A new person logs in with a code from Telegram, there is no password yet.

    The caller commits.
    """
    if user_id is None:
        user = User(**data.model_dump(include=PERSONAL))
        await save(tenant.session, user, commit=False)
        user_id = user.id
    return await _hire(tenant, user_id, data, commit=False)


async def _works_elsewhere(tenant: Tenant, user_id: uuid.UUID) -> bool:
    async with AsyncSessionLocal() as everywhere:
        statement = select(func.count(Membership.id)).where(
            Membership.user_id == user_id,
            Membership.centre_id != tenant.centre.id,
            Membership.deleted_at.is_(None),
        )
        return (await everywhere.exec(statement)).one() > 0


async def _teaches(tenant: Tenant, member_id: uuid.UUID) -> bool:
    statement = (
        select(GroupTeacher.id)
        .join(Group, Group.id == GroupTeacher.group_id)
        .where(
            GroupTeacher.membership_id == member_id,
            GroupTeacher.valid_to.is_(None),
            Group.status.in_(RUNNING),
            Group.deleted_at.is_(None),
        )
        .limit(1)
    )
    return (await tenant.session.exec(statement)).first() is not None


async def update_staff(tenant: Tenant, member: Membership, data: StaffUpdate) -> None:
    """`member` is loaded WITH_DETAILS."""
    sent = data.model_fields_set
    is_self = member.id == tenant.id
    if is_self and sent - PERSONAL:
        raise ApiError(ErrorCode.OWN_JOB)
    if not is_self:
        _check_power(tenant, member.roles)

    if personal := sent & PERSONAL:
        if not is_self and await _works_elsewhere(tenant, member.user_id):
            raise ApiError(ErrorCode.WORKS_ELSEWHERE)
        for key, value in data.model_dump(include=personal).items():
            setattr(member.user, key, value)
    for key in sent & {"is_active", "hired_on", "left_on"}:
        setattr(member, key, getattr(data, key))
    if data.role_ids is not None:
        roles = await _get_roles(tenant, data.role_ids)
        await _set_roles(tenant, member, member.roles, roles)
    if "branch_ids" in sent:
        await _set_branches(tenant, member, data.branch_ids)
    await save(tenant.session, member)


async def reset_password(tenant: Tenant, member: Membership, password: str) -> None:
    """For somebody who has forgotten it. Your own is changed in /auth/password.

    A person who also works in another centre would lose that account as well, so
    only they themselves can change it.
    """
    if member.id == tenant.id:
        raise ApiError(ErrorCode.OWN_JOB)
    _check_power(tenant, member.roles)
    if await _works_elsewhere(tenant, member.user_id):
        raise ApiError(ErrorCode.WORKS_ELSEWHERE)
    set_password(member.user, password)
    record(tenant.session, member, AuditAction.UPDATE, {}, {"password": "***"})
    await save(tenant.session, member.user)


async def delete_staff(tenant: Tenant, member: Membership) -> None:
    """The account itself stays: other centres and the history may need it."""
    if member.id == tenant.id:
        raise ApiError(ErrorCode.OWN_JOB)
    _check_power(tenant, member.roles)
    if await _teaches(tenant, member.id):
        raise ApiError(ErrorCode.STILL_TEACHES)
    member.is_active = False
    member.left_on = member.left_on or clock.today()
    member.deleted_at = clock.now()
    await save(tenant.session, member)


# --- working time ---------------------------------------------------------


async def set_work_hours(
    tenant: Tenant, member_id: uuid.UUID, days: list[WorkHoursRow]
) -> None:
    await tenant.session.exec(
        delete(WorkHours).where(WorkHours.membership_id == member_id)
    )
    rows = [WorkHours(**day.model_dump(), membership_id=member_id) for day in days]
    await save(tenant.session, *rows)


async def set_attendance(
    tenant: Tenant, member_id: uuid.UUID, day: date, data: StaffAttendanceInput
) -> StaffAttendance:
    if data.check_in and data.check_out and data.check_out < data.check_in:
        raise ApiError(ErrorCode.WRONG_DATES)
    statement = select(StaffAttendance).where(
        StaffAttendance.membership_id == member_id, StaffAttendance.day == day
    )
    row = (await tenant.session.exec(statement)).first()
    if row is None:
        row = StaffAttendance(membership_id=member_id, day=day)
    row.status = data.status
    row.note = data.note
    row.check_in = clock.at(day, data.check_in) if data.check_in else None
    row.check_out = clock.at(day, data.check_out) if data.check_out else None
    await save(tenant.session, row)
    return row
