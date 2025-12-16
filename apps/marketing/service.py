from typing import List
from apps.branch.models import Branch
from apps.db.commands import custom_select
from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.service import BaseService
from apps.types import LeadStatus

from .models import LeadLifeCycle, Leads

from .schemas import (
    LeadCreateSchema, 
    LeadUpdateSchema, 
    LeadReadSchema,
    
    LeadLifeCycleCreateSchema,
    LeadLifeCycleReadSchema,
    LeadLifeCycleUpdateSchema
)


class LeadService(BaseService[Leads, LeadCreateSchema, LeadUpdateSchema]):
    model = Leads


    @classmethod
    async def get_branch_leads(
        cls,
        branch_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
        lead_status: LeadStatus | None = None
    ) -> List[LeadReadSchema]:
        
        statement = (
            custom_select(Leads, commons)
            .join(LeadLifeCycle)
            .where(Leads.branch_id == branch_id)
            .where(LeadLifeCycle.new_status == lead_status if lead_status is not None else True)
        )
        leads = await session.exec(statement)

        return leads.all()

    @classmethod
    async def get_centre_leads(
        cls,
        centre_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
        lead_status: LeadStatus | None = None
    ) -> List[LeadReadSchema]:
        
        statement = (
            custom_select(Leads, commons)
            .join(Branch)
            .join(LeadLifeCycle)
            .where(Branch.centre_id == centre_id)
            .where(LeadLifeCycle.new_status == lead_status if lead_status is not None else True)
        )

        leads = await session.exec(statement)

        return leads.all()
    

    @classmethod
    async def update_lead_status(
        cls,
        lead_id: str,
        new_status: LeadStatus,
        session: SessionDependency
    ) -> LeadReadSchema:
        
        lead = await cls.get_by_id(lead_id, session)

        if not lead:
            raise ValueError("Lead not found")

        old_status = LeadStatus(lead.status)
        
        # Create lifecycle record
        lifecycle = LeadLifeCycle(
            lead_id=lead.id,
            old_status=old_status,
            new_status=new_status
        )
        session.add(lifecycle)
        
        # Update lead status
        lead.status = new_status
        session.add(lead)
        
        await session.commit()
        await session.refresh(lead)

        return lead
    



class LeadLifeCycleService(BaseService[LeadLifeCycle, LeadLifeCycleCreateSchema, LeadLifeCycleUpdateSchema]):
    model = LeadLifeCycle
    

