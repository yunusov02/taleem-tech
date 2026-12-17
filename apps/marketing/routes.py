import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from apps import clock
from apps.auth.permissions import Permission
from apps.auth.tenancy import Tenant, TenantDependency, can, owned
from apps.crud import PageParameters, matches, paginate, soft_delete
from apps.marketing import campaigns as campaign_service
from apps.marketing import service, tasks
from apps.marketing.models import Campaign, Lead, LeadTask
from apps.marketing.schemas import (
    BoardColumn,
    CampaignInput,
    CampaignRead,
    CampaignUpdate,
    ConvertInput,
    FunnelRow,
    LeadInput,
    LeadRead,
    LeadUpdate,
    MoveInput,
    SamePhone,
    StageChangeRead,
    StageRead,
    StagesInput,
    TaskInput,
    TaskRead,
    TaskUpdate,
    TrialInput,
)
from apps.schemas import Page
from apps.types import LeadSource, PhoneNumber

leads = APIRouter()
lead_stages = APIRouter()
lead_tasks = APIRouter()
campaigns = APIRouter()

READ = can(Permission.LEADS_READ)
MANAGE = can(Permission.LEADS_MANAGE)
OwnedLead = Annotated[Lead, owned(Lead, "lead_id")]
OwnedTask = Annotated[LeadTask, owned(LeadTask, "task_id")]
OwnedCampaign = Annotated[Campaign, owned(Campaign, "campaign_id")]


async def _detail(tenant: Tenant, lead_id: uuid.UUID) -> Lead:
    return await tenant.get(Lead, lead_id, *service.WITH_DETAILS, fresh=True)


@lead_stages.get("", response_model=list[StageRead], dependencies=[READ])
async def list_stages(tenant: TenantDependency):
    """Columns of the board, from left to right."""
    return await service.get_stages(tenant)


def _lead_filters(
    branch_id: uuid.UUID | None = None,
    source: LeadSource | None = None,
    assigned_to_id: uuid.UUID | None = None,
    campaign_id: uuid.UUID | None = None,
) -> list:
    """The same for the list and for the board."""
    wanted = {
        Lead.branch_id: branch_id,
        Lead.source: source,
        Lead.assigned_to_id: assigned_to_id,
        Lead.campaign_id: campaign_id,
    }
    return [column == value for column, value in wanted.items() if value is not None]


LeadFilters = Annotated[list, Depends(_lead_filters)]


@lead_stages.put(
    "", response_model=list[StageRead], dependencies=[can(Permission.SETTINGS_MANAGE)]
)
async def set_stages(data: StagesInput, tenant: TenantDependency):
    """The whole board in the new order. Only an empty stage can be removed."""
    await service.set_stages(tenant, data)
    return await service.get_stages(tenant)


@leads.get("", response_model=Page[LeadRead], dependencies=[READ])
async def list_leads(
    tenant: TenantDependency,
    page: PageParameters,
    filters: LeadFilters,
    stage_id: uuid.UUID | None = None,
):
    statement = (
        tenant.select(Lead)
        .where(*matches(page.q, Lead.name, Lead.phone_number), *filters)
        .options(*service.WITH_DETAILS)
    )
    if stage_id is not None:
        statement = statement.where(Lead.stage_id == stage_id)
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


@leads.get("/board", response_model=list[BoardColumn], dependencies=[READ])
async def get_board(
    tenant: TenantDependency,
    filters: LeadFilters,
    q: Annotated[str | None, Query(max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
):
    """The newest leads of every stage. More of one stage: `/leads?stage_id=&skip=`."""
    conditions = [*filters, *matches(q, Lead.name, Lead.phone_number)]
    return await service.get_board(tenant, conditions, limit)


@leads.get("/same-phone", response_model=SamePhone, dependencies=[READ])
async def find_by_phone(tenant: TenantDependency, phone_number: PhoneNumber):
    """Leads and students with this phone number."""
    return await service.find_by_phone(tenant, phone_number)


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


@leads.post(
    "/{lead_id}/student",
    response_model=LeadRead,
    dependencies=[MANAGE, can(Permission.STUDENTS_MANAGE)],
)
async def convert_lead(lead: OwnedLead, data: ConvertInput, tenant: TenantDependency):
    """The lead becomes a student and moves to the stage of success."""
    await service.convert_lead(tenant, lead.id, data)
    return await _detail(tenant, lead.id)


@leads.put("/{lead_id}/trial", response_model=TaskRead, dependencies=[MANAGE])
async def set_trial(lead: OwnedLead, data: TrialInput, tenant: TenantDependency):
    """Invite to a lesson. Calling it again chooses another lesson."""
    trial = await tasks.set_trial(tenant, lead.id, data)
    return await _task(tenant, trial.id)


@leads.post(
    "/{lead_id}/tasks",
    response_model=TaskRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[MANAGE],
)
async def create_task(lead: OwnedLead, data: TaskInput, tenant: TenantDependency):
    task = await tasks.create_task(tenant, lead, data)
    return await _task(tenant, task.id)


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


# --- tasks ----------------------------------------------------------------


async def _task(tenant: Tenant, task_id: uuid.UUID) -> LeadTask:
    return await tenant.get(LeadTask, task_id, *tasks.WITH_DETAILS, fresh=True)


@lead_tasks.get("", response_model=Page[TaskRead], dependencies=[READ])
async def list_tasks(
    tenant: TenantDependency,
    page: PageParameters,
    lead_id: uuid.UUID | None = None,
    assigned_to_id: uuid.UUID | None = None,
    is_done: bool | None = None,
    due_to: date | None = None,
):
    """For today: `is_done=false&due_to=<today>`, with everything that is overdue."""
    statement = tenant.select(LeadTask).options(*tasks.WITH_DETAILS)
    statement = statement.join(Lead, Lead.id == LeadTask.lead_id).where(
        Lead.deleted_at.is_(None), *matches(page.q, Lead.name, Lead.phone_number)
    )
    if lead_id is not None:
        statement = statement.where(LeadTask.lead_id == lead_id)
    if assigned_to_id is not None:
        statement = statement.where(LeadTask.assigned_to_id == assigned_to_id)
    if is_done is not None:
        statement = statement.where(LeadTask.done_at.is_not(None) == is_done)
    if due_to is not None:
        statement = statement.where(LeadTask.due_at < clock.at(due_to + clock.DAY))
    return await paginate(tenant.session, statement, page, LeadTask.due_at, LeadTask.id)


@lead_tasks.patch("/{task_id}", response_model=TaskRead, dependencies=[MANAGE])
async def update_task(task: OwnedTask, data: TaskUpdate, tenant: TenantDependency):
    """`is_done` finishes the task or opens it again."""
    await tasks.update_task(tenant, task, data)
    return await _task(tenant, task.id)


@lead_tasks.delete(
    "/{task_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[MANAGE]
)
async def delete_task(task: OwnedTask, tenant: TenantDependency) -> None:
    await soft_delete(tenant.session, task)


# --- campaigns ------------------------------------------------------------


@campaigns.get("", response_model=Page[CampaignRead], dependencies=[READ])
async def list_campaigns(
    tenant: TenantDependency, page: PageParameters, branch_id: uuid.UUID | None = None
):
    """Advertisements with their links, the newest first."""
    return await campaign_service.list_campaigns(tenant, page, branch_id)


@campaigns.post(
    "",
    response_model=CampaignRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[MANAGE],
)
async def create_campaign(data: CampaignInput, tenant: TenantDependency):
    campaign = await campaign_service.create_campaign(tenant, data)
    return await campaign_service.describe(tenant, campaign.id)


@campaigns.patch("/{campaign_id}", response_model=CampaignRead, dependencies=[MANAGE])
async def update_campaign(
    campaign: OwnedCampaign, data: CampaignUpdate, tenant: TenantDependency
):
    """The links stay the same, so leads keep coming."""
    await campaign_service.update_campaign(tenant, campaign, data)
    return await campaign_service.describe(tenant, campaign.id)


@campaigns.delete(
    "/{campaign_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[MANAGE]
)
async def delete_campaign(campaign: OwnedCampaign, tenant: TenantDependency) -> None:
    """Its links stop working. The leads stay."""
    await soft_delete(tenant.session, campaign)
