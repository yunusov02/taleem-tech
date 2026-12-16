from typing import Annotated

from fastapi import APIRouter, status
from sqlmodel import select

from apps.auth.models import Membership
from apps.auth.permissions import Permission
from apps.auth.tenancy import EVERYBODY, TenantDependency, can, owned
from apps.branch.models import Branch
from apps.branch.schemas import BranchInput, BranchRead, BranchUpdate
from apps.crud import PageParameters, apply, matches, paginate, save, soft_delete
from apps.errors import conflict
from apps.group.models import Group
from apps.schemas import Page
from apps.student.models import Student
from apps.types import GroupStatus, StudentStatus

router = APIRouter()

MANAGE = can(Permission.BRANCHES_MANAGE)
OwnedBranch = Annotated[Branch, owned(Branch, "branch_id")]


@router.get("", response_model=Page[BranchRead], dependencies=[EVERYBODY])
async def list_branches(tenant: TenantDependency, page: PageParameters):
    statement = tenant.select(Branch).where(*matches(page.q, Branch.name))
    return await paginate(tenant.session, statement, page, Branch.name)


@router.get("/{branch_id}", response_model=BranchRead, dependencies=[EVERYBODY])
async def get_branch(branch: OwnedBranch):
    return branch


@router.post(
    "",
    response_model=BranchRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[MANAGE],
)
async def create_branch(data: BranchInput, tenant: TenantDependency):
    await tenant.check((Membership, data.manager_id))
    branch = Branch(**data.model_dump())
    await save(tenant.session, branch)
    return branch


@router.patch("/{branch_id}", response_model=BranchRead, dependencies=[MANAGE])
async def update_branch(
    branch: OwnedBranch, data: BranchUpdate, tenant: TenantDependency
):
    await tenant.check((Membership, data.manager_id))
    apply(branch, data)
    await save(tenant.session, branch)
    return branch


@router.delete(
    "/{branch_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[MANAGE]
)
async def delete_branch(branch: OwnedBranch, tenant: TenantDependency) -> None:
    for model, finished in (
        (Student, [StudentStatus.GRADUATED, StudentStatus.LEFT]),
        (Group, [GroupStatus.COMPLETED, GroupStatus.CANCELLED]),
    ):
        statement = select(model.id).where(
            model.branch_id == branch.id, model.status.not_in(finished)
        )
        if (await tenant.session.exec(statement.limit(1))).first():
            raise conflict("The branch still has active students or groups")
    await soft_delete(tenant.session, branch)
