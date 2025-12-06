from typing import List
from apps.branch.models import Branch
from apps.db.commands import custom_select
from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.service import BaseService
from apps.types import LeadStatus

from .models import Leads

from .schemas import LeadCreateSchema, LeadUpdateSchema, LeadReadSchema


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
        
        statement = custom_select(
            Leads, 
            commons, 
            Leads.branch_id == branch_id,
            Leads.status == lead_status if lead_status is not None else True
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
            .where(Branch.centre_id == centre_id)
            .where(Leads.status == lead_status if lead_status is not None else True)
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

        lead.status = new_status

        session.add(lead)
        await session.commit()
        await session.refresh(lead)

        return lead
    


