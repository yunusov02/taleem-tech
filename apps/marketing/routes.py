from fastapi import APIRouter, HTTPException, status

from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.errors import ResourceNotFound


from .models import Leads
from .schemas import (
    LeadReadSchema,
    LeadCreateSchema,
    LeadUpdateSchema,
)

from .service import LeadService



leads = APIRouter()


@leads.get('/', response_model=list[LeadReadSchema])
async def get_all_leads(
    session: SessionDependency,
    commons: CommonParametersDependency
) -> list[LeadReadSchema]:
    
    leads = await LeadService.get_all(session, commons)

    return leads


@leads.get('/{lead_id}', response_model=LeadReadSchema)
async def get_lead_by_id(
    lead_id: str,
    session: SessionDependency
) -> LeadReadSchema | None:
    
    lead = await LeadService.get_by_id(lead_id, session)
    
    if lead is None:
        ResourceNotFound("Lead")

    return lead


@leads.post('/', response_model=LeadReadSchema)
async def create_lead(
    lead_data: LeadCreateSchema,
    session: SessionDependency
) -> LeadReadSchema | None:
    
    lead = await LeadService.create(lead_data, session)

    return lead


@leads.put('/{lead_id}', response_model=LeadReadSchema, status_code=status.HTTP_200_OK)
async def update_lead(
    lead_id: str,
    lead_data: LeadUpdateSchema,
    session: SessionDependency
) -> LeadReadSchema | None:
    
    lead = await LeadService.update(lead_id, lead_data, session)

    if lead is None:
        ResourceNotFound("Lead")

    return lead

@leads.delete('/{lead_id}', status_code=status.HTTP_204_NO_CONTENT)
async def update_lead(
    lead_id: str,
    session: SessionDependency
):
    
    lead = await LeadService.delete(lead_id, session)

    if lead is None:
        ResourceNotFound("Lead")


