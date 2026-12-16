from fastapi import APIRouter, status

from apps.auth.dependencies import SALES
from apps.auth.tenancy import OwnedLead, TenantDependency
from apps.branch.models import Branch
from apps.course.models import Course
from apps.dependencies import CommonParametersDependency, SessionDependency

from .models import Leads
from .schemas import LeadCreateSchema, LeadReadSchema, LeadUpdateSchema
from .service import LeadService

leads = APIRouter(dependencies=[SALES])


@leads.get("/", response_model=list[LeadReadSchema])
async def get_all_leads(
    session: SessionDependency,
    commons: CommonParametersDependency,
    tenant: TenantDependency,
):
    return await LeadService.get_all(session, commons, tenant.owns(Leads))


@leads.get("/{lead_id}", response_model=LeadReadSchema)
async def get_lead_by_id(lead: OwnedLead):
    return lead


@leads.post("/", response_model=LeadReadSchema, status_code=status.HTTP_201_CREATED)
async def create_lead(
    lead_data: LeadCreateSchema,
    session: SessionDependency,
    tenant: TenantDependency,
):
    await tenant.check((Branch, lead_data.branch_id), (Course, lead_data.course_id))
    lead_data.author_id = tenant.user.id
    return await LeadService.create(lead_data, session)


@leads.put("/{lead_id}", response_model=LeadReadSchema)
async def update_lead(
    lead: OwnedLead,
    lead_data: LeadUpdateSchema,
    session: SessionDependency,
    tenant: TenantDependency,
):
    await tenant.check((Course, lead_data.course_id))
    return await LeadService.update(lead.id, lead_data, session)


@leads.delete("/{lead_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_lead(lead: OwnedLead, session: SessionDependency) -> None:
    await LeadService.delete(lead.id, session)
