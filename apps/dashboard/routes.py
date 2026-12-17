import uuid

from fastapi import APIRouter

from apps.auth.permissions import Permission
from apps.auth.tenancy import EVERYBODY, TenantDependency, can
from apps.dashboard.overview import get_overview
from apps.dashboard.schemas import Dashboard, Overview
from apps.dashboard.service import get_dashboard

router = APIRouter()


@router.get("", response_model=Dashboard, dependencies=[EVERYBODY])
async def dashboard(tenant: TenantDependency, branch_id: uuid.UUID | None = None):
    """Everybody sees the parts that their role allows; a teacher sees own groups."""
    return await get_dashboard(tenant, branch_id)


@router.get(
    "/overview", response_model=Overview, dependencies=[can(Permission.FINANCE_READ)]
)
async def overview(tenant: TenantDependency, branch_id: uuid.UUID | None = None):
    """The month for a director: the money, the branches and what needs somebody."""
    return await get_overview(tenant, branch_id)
