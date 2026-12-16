import uuid
from typing import Annotated

from fastapi import APIRouter, status
from pydantic import Field
from sqlmodel import select

from apps.auth.models import Membership, MembershipRole, Role
from apps.auth.permissions import Permission
from apps.auth.tenancy import EVERYBODY, Tenant, TenantDependency, can, owned
from apps.crud import apply, save, soft_delete
from apps.errors import conflict, forbidden
from apps.schemas import Input, Output, partial
from apps.types import RoleCode

router = APIRouter()

MANAGE = can(Permission.ROLES_MANAGE)
OwnedRole = Annotated[Role, owned(Role, "role_id")]


class RoleInput(Input):
    name: str = Field(min_length=2, max_length=50)
    permissions: list[Permission] = []
    own_groups_only: bool = False


RoleUpdate = partial("RoleUpdate", RoleInput)


class RoleRead(Output):
    id: uuid.UUID
    code: RoleCode | None
    name: str
    permissions: list[str]
    own_groups_only: bool


def _check_permissions(tenant: Tenant, permissions: list[Permission] | None) -> None:
    if not set(permissions or []) <= tenant.permissions:
        raise forbidden("You cannot give a permission that you do not have")


@router.get("", response_model=list[RoleRead], dependencies=[EVERYBODY])
async def list_roles(tenant: TenantDependency):
    statement = select(Role).order_by(Role.created_at, Role.name)
    return (await tenant.session.exec(statement)).all()


@router.get("/permissions", dependencies=[EVERYBODY])
async def list_permissions() -> list[Permission]:
    """Everything that can be put into a role."""
    return list(Permission)


@router.post(
    "",
    response_model=RoleRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[MANAGE],
)
async def create_role(data: RoleInput, tenant: TenantDependency):
    _check_permissions(tenant, data.permissions)
    role = Role(**data.model_dump())
    await save(tenant.session, role)
    return role


@router.patch("/{role_id}", response_model=RoleRead, dependencies=[MANAGE])
async def update_role(role: OwnedRole, data: RoleUpdate, tenant: TenantDependency):
    if role.code is RoleCode.CEO:
        raise forbidden("The director's role always has every permission")
    _check_permissions(tenant, data.permissions)
    apply(role, data)
    await save(tenant.session, role)
    return role


@router.delete(
    "/{role_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[MANAGE]
)
async def delete_role(role: OwnedRole, tenant: TenantDependency) -> None:
    if role.code is not None:
        raise conflict("A built-in role cannot be deleted, only changed")
    used = (
        select(Membership.id)
        .join(MembershipRole, MembershipRole.membership_id == Membership.id)
        .where(MembershipRole.role_id == role.id)
        .limit(1)
    )
    if (await tenant.session.exec(used)).first():
        raise conflict("Somebody still has this role")
    await soft_delete(tenant.session, role)
