"""Who is asking, in which centre, and what they may see.

Three layers protect data:
1. Row level security hides other centres (apps/db/session.py).
2. `visible` limits a person to their branches and, for teachers, to their groups.
3. `can(...)` on a route checks the permission.
"""

import uuid
from dataclasses import dataclass
from typing import Annotated, Any, TypeVar

from fastapi import Depends, Path, Request
from sqlalchemy import ColumnElement, or_
from sqlalchemy.orm.interfaces import ORMOption
from sqlmodel import SQLModel, func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.analytics.models import StudentContact
from apps.assistant.models import AssistantChat, AssistantConnection
from apps.auth.models import Membership, MembershipBranch, MembershipRole, Role
from apps.auth.permissions import Permission
from apps.auth.security import password_version, read_token
from apps.auth.session import TokenDependency
from apps.branch.models import Branch
from apps.brand.hosts import own_of
from apps.calls.models import PhoneCall
from apps.centre.models import Centre
from apps.chat.models import Chat, ChatMember
from apps.coins.models import PrizeOrder
from apps.db.session import Scope, SessionDependency, enter_centre
from apps.documents.models import Contract
from apps.enrollment.models import Discount, Enrollment, Freeze
from apps.errors import ApiError, ErrorCode, not_found
from apps.finance.models import CashEntry, CashShift, ExpenseTemplate, Payroll
from apps.group.models import Group, GroupTeacher, GroupTime, WaitlistEntry
from apps.hiring.models import Candidate, Vacancy
from apps.homes.models import StudentHome
from apps.hr.models import SalaryRule
from apps.lessons.models import Lesson
from apps.marketing.models import Campaign, Lead, LeadTask
from apps.messaging.models import Message
from apps.online.models import OnlinePayment
from apps.payments.models import LedgerEntry, Payment
from apps.room.models import Room
from apps.student.models import Student
from apps.study.models import Certificate, Exam, Material
from apps.users.models import User
from apps.work.models import Observation, StaffDocument, StaffLeave

Model = TypeVar("Model", bound=SQLModel)

# Where a table says which branch or which group a row belongs to.
BRANCH_COLUMN: dict[type[SQLModel], Any] = {
    Branch: Branch.id,
    Room: Room.branch_id,
    Student: Student.branch_id,
    Group: Group.branch_id,
    Payment: Payment.branch_id,
    LedgerEntry: LedgerEntry.branch_id,
    CashShift: CashShift.branch_id,
    CashEntry: CashEntry.branch_id,
    ExpenseTemplate: ExpenseTemplate.branch_id,
    Lead: Lead.branch_id,
    Campaign: Campaign.branch_id,
    Message: Message.branch_id,
}
GROUP_COLUMN: dict[type[SQLModel], Any] = {
    Group: Group.id,
    GroupTime: GroupTime.group_id,
    Enrollment: Enrollment.group_id,
    Lesson: Lesson.group_id,
    Exam: Exam.group_id,
}

# Rows about somebody who works here: `membership_id` says about whom.
OF_STAFF = (
    Payroll,
    SalaryRule,
    StaffDocument,
    StaffLeave,
    Observation,
    AssistantConnection,
)
# And about a student.
OF_STUDENT = (
    OnlinePayment,
    Contract,
    PrizeOrder,
    Certificate,
    StudentContact,
    StudentHome,
)


@dataclass(frozen=True)
class ActiveRole:
    id: uuid.UUID
    name: str
    permissions: frozenset[str]
    own_groups_only: bool


@dataclass
class Tenant:
    """The current person in the current centre."""

    session: AsyncSession
    user: User
    membership: Membership
    centre: Centre
    roles: list[ActiveRole]
    branch_ids: frozenset[uuid.UUID] | None  # None: every branch

    @property
    def id(self) -> uuid.UUID:
        """For `created_by_id` and the like."""
        return self.membership.id

    @property
    def permissions(self) -> frozenset[str]:
        return frozenset().union(*(role.permissions for role in self.roles))

    def can(self, permission: Permission) -> bool:
        return permission.value in self.permissions

    def require(self, permission: Permission) -> None:
        if not self.can(permission):
            raise ApiError(ErrorCode.FORBIDDEN)

    @property
    def own_groups_only(self) -> bool:
        """One wider role is enough to lift the restriction."""
        return all(role.own_groups_only for role in self.roles)

    def _own_groups(self) -> Any:
        today = clock.today()
        return select(GroupTeacher.group_id).where(
            GroupTeacher.membership_id == self.id,
            or_(GroupTeacher.valid_to.is_(None), GroupTeacher.valid_to >= today),
        )

    def visible(self, model: type[SQLModel]) -> list[ColumnElement[bool]]:
        """Conditions for a list query. Never forget them: `tenant.select` adds them."""
        rules = []

        # What somebody asks the AI is nobody else's business. Which programs read the
        # data of the centre is also the business of whoever answers for its settings.
        if model is AssistantChat or (
            model is AssistantConnection and not self.can(Permission.SETTINGS_MANAGE)
        ):
            rules.append(model.membership_id == self.id)
        # Nor is what colleagues write to each other, not even the director's.
        if model is Chat:
            own = select(ChatMember.chat_id).where(
                ChatMember.membership_id == self.id, ChatMember.left_at.is_(None)
            )
            rules.append(Chat.id.in_(own))

        if self.branch_ids is not None:
            if model in BRANCH_COLUMN:
                rules.append(BRANCH_COLUMN[model].in_(self.branch_ids))
            elif model in GROUP_COLUMN:
                groups = select(Group.id).where(Group.branch_id.in_(self.branch_ids))
                rules.append(GROUP_COLUMN[model].in_(groups))
            elif model in (Discount, Freeze):
                allowed = select(Enrollment.id).where(*self.visible(Enrollment))
                rules.append(model.enrollment_id.in_(allowed))
            elif model is WaitlistEntry:
                allowed = select(Student.id).where(*self.visible(Student))
                rules.append(WaitlistEntry.student_id.in_(allowed))
            elif model is Material:
                groups = select(Group.id).where(*self.visible(Group))
                rules.append(
                    or_(Material.group_id.is_(None), Material.group_id.in_(groups))
                )
            elif model in OF_STUDENT:
                allowed = select(Student.id).where(*self.visible(Student))
                rules.append(model.student_id.in_(allowed))
            elif model in OF_STAFF:
                allowed = select(Membership.id).where(*self.visible(Membership))
                rules.append(model.membership_id.in_(allowed))
            elif model in (Vacancy, PhoneCall):
                rules.append(
                    or_(
                        model.branch_id.is_(None),
                        model.branch_id.in_(self.branch_ids),
                    )
                )
            elif model is Candidate:
                allowed = select(Vacancy.id).where(*self.visible(Vacancy))
                rules.append(
                    or_(
                        Candidate.vacancy_id.is_(None),
                        Candidate.vacancy_id.in_(allowed),
                    )
                )
            elif model is LeadTask:
                allowed = select(Lead.id).where(*self.visible(Lead))
                rules.append(LeadTask.lead_id.in_(allowed))
            elif model is Membership:
                colleagues = select(MembershipBranch.membership_id).where(
                    MembershipBranch.branch_id.in_(self.branch_ids)
                )
                rules.append(
                    or_(Membership.all_branches, Membership.id.in_(colleagues))
                )

        if self.own_groups_only:
            own = self._own_groups()
            if model is Lesson:
                rules.append(
                    or_(
                        Lesson.group_id.in_(own),
                        Lesson.teacher_id == self.id,
                        Lesson.substitute_teacher_id == self.id,
                    )
                )
            elif model in GROUP_COLUMN:
                rules.append(GROUP_COLUMN[model].in_(own))
            elif model is Student:
                students = select(Enrollment.student_id).where(
                    Enrollment.group_id.in_(own), Enrollment.deleted_at.is_(None)
                )
                rules.append(Student.id.in_(students))
            elif model in (Certificate, StudentContact, StudentHome):
                students = select(Student.id).where(*self.visible(Student))
                rules.append(model.student_id.in_(students))
            elif model is Material:
                rules.append(
                    or_(Material.group_id.is_(None), Material.group_id.in_(own))
                )
            elif model is Message:
                students = select(Student.id).where(*self.visible(Student))
                rules.append(Message.student_id.in_(students))

        return rules

    def select(self, model: type[Model], *columns: Any) -> Any:
        """Start of every query for data that is shown to this person."""
        return select(model, *columns).where(*self.visible(model))

    async def get(
        self,
        model: type[Model],
        obj_id: uuid.UUID,
        *options: ORMOption,
        fresh: bool = False,
        lock: bool = False,
    ) -> Model:
        """Load one row. Somebody else's row looks like a missing one.

        `fresh` replaces what the session already knows about the row. `lock` does the
        same, because the row may have changed while waiting for the lock.
        """
        statement = self.select(model).where(model.id == obj_id).options(*options)
        if lock:
            statement = statement.with_for_update(of=model)
        if lock or fresh:
            statement = statement.execution_options(populate_existing=True)
        row = (await self.session.exec(statement)).first()
        if row is None:
            raise not_found(model.__name__)
        return row

    async def check(self, *references: tuple[type[SQLModel], uuid.UUID | None]) -> None:
        """Verify ids that came in a request body. None (not sent) is skipped."""
        for model, obj_id in references:
            if obj_id is not None:
                await self.get(model, obj_id)


def membership_query() -> Any:
    """A membership with its roles and branches, in a single query."""
    roles = (
        select(
            func.json_agg(
                func.json_build_object(
                    "id",
                    Role.id,
                    "name",
                    Role.name,
                    "permissions",
                    Role.permissions,
                    "own_groups_only",
                    Role.own_groups_only,
                )
            )
        )
        .join(MembershipRole, MembershipRole.role_id == Role.id)
        .where(MembershipRole.membership_id == Membership.id)
        .where(Role.deleted_at.is_(None))
        .correlate(Membership)
        .scalar_subquery()
    )
    branches = (
        select(func.json_agg(MembershipBranch.branch_id))
        .where(MembershipBranch.membership_id == Membership.id)
        .correlate(Membership)
        .scalar_subquery()
    )
    return (
        select(User, Membership, Centre, roles, branches)
        .join(Membership, Membership.user_id == User.id)
        .join(Centre, Centre.id == Membership.centre_id)
        .where(User.is_active, Membership.is_active, Centre.is_active)
    )


def _as_uuid(value: Any) -> uuid.UUID | None:
    try:
        return uuid.UUID(value)
    except (TypeError, ValueError):
        return None


async def load_tenant(
    session: AsyncSession, membership_id: uuid.UUID, role_id: uuid.UUID | None = None
) -> Tenant | None:
    """Bind the session to the centre of this membership.

    None: the person, the job or the centre is no longer active.
    """
    statement = membership_query().where(Membership.id == membership_id)
    row = (await session.exec(statement)).first()
    if row is None:
        return None

    user, membership, centre, roles, branches = row
    tenant = Tenant(
        session=session,
        user=user,
        membership=membership,
        centre=centre,
        roles=[
            ActiveRole(
                id=uuid.UUID(role["id"]),
                name=role["name"],
                permissions=frozenset(role["permissions"]),
                own_groups_only=role["own_groups_only"],
            )
            for role in roles or []
            # After switching to one role only that role counts.
            if role_id is None or role["id"] == str(role_id)
        ],
        branch_ids=(
            None
            if membership.all_branches
            else frozenset(uuid.UUID(branch) for branch in branches or [])
        ),
    )
    names = tuple(sorted(role.name for role in tenant.roles))
    await enter_centre(session, Scope(centre.id, membership.id, names))
    return tenant


async def get_tenant(
    request: Request, token: TokenDependency, session: SessionDependency
) -> Tenant:
    payload = await read_token(token) or {}
    membership_id = _as_uuid(payload.get("membership"))
    tenant = None
    if membership_id is not None:
        role_id = _as_uuid(payload.get("role"))
        tenant = await load_tenant(session, membership_id, role_id)
    own = own_of(request)
    if (
        tenant is None
        or payload.get("password") != password_version(tenant.user)
        # The name belonged to another centre when the session was opened.
        or (own is not None and own.centre_id != tenant.centre.id)
    ):
        raise ApiError(ErrorCode.UNAUTHORIZED, headers={"WWW-Authenticate": "Bearer"})
    return tenant


TenantDependency = Annotated[Tenant, Depends(get_tenant)]


class PermissionCheck:
    """The person needs at least one of the permissions."""

    def __init__(self, *permissions: Permission):
        self.permissions = permissions

    def __call__(self, tenant: TenantDependency) -> None:
        if not any(tenant.can(permission) for permission in self.permissions):
            raise ApiError(ErrorCode.FORBIDDEN)


def can(*permissions: Permission) -> Any:
    """Route-level check: `dependencies=[can(Permission.LEADS_READ)]`."""
    return Depends(PermissionCheck(*permissions))


# For the few routes that everybody in the centre may use. Having to write it down
# makes a forgotten permission visible: tests/test_access.py looks for both.
def _everybody(tenant: TenantDependency) -> None:
    """Being logged in is enough."""


EVERYBODY = Depends(_everybody)


def owned(model: type[Model], parameter: str, *options: ORMOption) -> Any:
    """Dependency that turns a path parameter into an object this person may see."""

    async def load(
        obj_id: Annotated[uuid.UUID, Path(alias=parameter)], tenant: TenantDependency
    ) -> Model:
        return await tenant.get(model, obj_id, *options)

    return Depends(load)
