import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, status

from apps.auth.permissions import Permission
from apps.auth.tenancy import Tenant, TenantDependency, can, owned
from apps.crud import PageParameters, matches, paginate, soft_delete
from apps.marketing import service
from apps.marketing.models import Lead
from apps.marketing.schemas import (
    FunnelRow,
    LeadInput,
    LeadRead,
    LeadUpdate,
    MoveInput,
    StageChangeRead,
    StageRead,
)
from apps.schemas import Page
from apps.types import LeadSource

leads = APIRouter()
lead_stages = APIRouter()

READ = can(Permission.LEADS_READ)
MANAGE = can(Permission.LEADS_MANAGE)
OwnedLead = Annotated[Lead, owned(Lead, "lead_id")]


async def _detail(tenant: Tenant, lead_id: uuid.UUID) -> Lead:
    return await tenant.get(Lead, lead_id, *service.WITH_DETAILS, fresh=True)


@lead_stages.get("", response_model=list[StageRead], dependencies=[READ])
async def list_stages(tenant: TenantDependency):
    """Columns of the board, from left to right."""
    return await service.get_stages(tenant)


@leads.get("", response_model=Page[LeadRead], dependencies=[READ])
async def list_leads(
    tenant: TenantDependency,
    page: PageParameters,
    branch_id: uuid.UUID | None = None,
    stage_id: uuid.UUID | None = None,
    source: LeadSource | None = None,
    assigned_to_id: uuid.UUID | None = None,
):
    statement = (
        tenant.select(Lead)
        .where(*matches(page.q, Lead.name, Lead.phone_number))
        .options(*service.WITH_DETAILS)
    )
    if branch_id is not None:
        statement = statement.where(Lead.branch_id == branch_id)
    if stage_id is not None:
        statement = statement.where(Lead.stage_id == stage_id)
    if source is not None:
        statement = statement.where(Lead.source == source)
    if assigned_to_id is not None:
        statement = statement.where(Lead.assigned_to_id == assigned_to_id)
    return await paginate(
        tenant.session, statement, page, Lead.created_at.desc(), Lead.id
    )


@leads.post(
    "",
    response_model=LeadRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[MANAGE],
)
async def create_lead(data: LeadInput, tenant: TenantDependency):
    lead = await service.create_lead(tenant, data)
    return await _detail(tenant, lead.id)


@leads.get("/funnel", response_model=list[FunnelRow], dependencies=[READ])
async def get_funnel(
    tenant: TenantDependency,
    branch_id: uuid.UUID | None = None,
    day_from: date | None = None,
    day_to: date | None = None,
):
    return await service.get_funnel(tenant, branch_id, day_from, day_to)


@leads.get("/{lead_id}", response_model=LeadRead, dependencies=[READ])
async def get_lead(lead: OwnedLead, tenant: TenantDependency):
    return await _detail(tenant, lead.id)


@leads.patch("/{lead_id}", response_model=LeadRead, dependencies=[MANAGE])
async def update_lead(lead: OwnedLead, data: LeadUpdate, tenant: TenantDependency):
    await service.update_lead(tenant, lead, data)
    return await _detail(tenant, lead.id)


@leads.post("/{lead_id}/stage", response_model=LeadRead, dependencies=[MANAGE])
async def move_lead(lead: OwnedLead, data: MoveInput, tenant: TenantDependency):
    await service.move_lead(tenant, lead.id, data)
    return await _detail(tenant, lead.id)


@leads.get(
    "/{lead_id}/history", response_model=list[StageChangeRead], dependencies=[READ]
)
async def get_history(lead: OwnedLead, tenant: TenantDependency):
    return await service.get_history(tenant, lead)


@leads.delete(
    "/{lead_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[MANAGE]
)
async def delete_lead(lead: OwnedLead, tenant: TenantDependency) -> None:
    await soft_delete(tenant.session, lead)
