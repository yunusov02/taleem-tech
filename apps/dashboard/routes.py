import uuid

from fastapi import APIRouter

from apps.auth.tenancy import EVERYBODY, TenantDependency
from apps.dashboard.schemas import Dashboard
from apps.dashboard.service import get_dashboard

router = APIRouter()


@router.get("", response_model=Dashboard, dependencies=[EVERYBODY])
async def dashboard(tenant: TenantDependency, branch_id: uuid.UUID | None = None):
    """Everybody sees the parts that their role allows; a teacher sees own groups."""
    return await get_dashboard(tenant, branch_id)
