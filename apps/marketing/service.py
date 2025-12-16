from typing import List
from sqlmodel import select, func, desc, col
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


    latest_lifecycle_subquery = (
        select(
            LeadLifeCycle.lead_id,
            func.max(LeadLifeCycle.created_at).label('max_created_at')
        )
        .group_by(LeadLifeCycle.lead_id)
    ).subquery()

    @classmethod
    async def get_branch_leads(
        cls,
        branch_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
        lead_status: LeadStatus | None = None
    ) -> List[LeadReadSchema]:
        
        # Subquery to get the latest lifecycle ID for each lead

        
        # Main query joining with the latest lifecycle
        statement = (
            custom_select(Leads, commons)
            .join(
                LeadLifeCycle,
                (Leads.id == LeadLifeCycle.lead_id)
            )
            .join(
                cls.latest_lifecycle_subquery,
                (LeadLifeCycle.lead_id == cls.latest_lifecycle_subquery.c.lead_id) &
                (LeadLifeCycle.created_at == cls.latest_lifecycle_subquery.c.max_created_at)
            )
            .where(Leads.branch_id == branch_id)
        )
        
        if lead_status is not None:
            statement = statement.where(LeadLifeCycle.new_status == lead_status)
        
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
        
        # Subquery to get the latest lifecycle ID for each lead
        latest_lifecycle_subquery = (
            select(
                LeadLifeCycle.lead_id,
                func.max(LeadLifeCycle.created_at).label('max_created_at')
            )
            .group_by(LeadLifeCycle.lead_id)
        ).subquery()
        
        # Main query joining with the latest lifecycle
        statement = (
            custom_select(Leads, commons)
            .join(Branch, Leads.branch_id == Branch.id)
            .join(
                LeadLifeCycle,
                (Leads.id == LeadLifeCycle.lead_id)
            )
            .join(
                cls.latest_lifecycle_subquery,
                (LeadLifeCycle.lead_id == cls.latest_lifecycle_subquery.c.lead_id) &
                (LeadLifeCycle.created_at == cls.latest_lifecycle_subquery.c.max_created_at)
            )
            .where(Branch.centre_id == centre_id)
        )
        
        if lead_status is not None:
            statement = statement.where(LeadLifeCycle.new_status == lead_status)

        leads = await session.exec(statement)

        return leads.all()
    

    @classmethod
    async def update_lead_status(
        cls,
        lead_id: str,
        session: SessionDependency
    ) -> LeadReadSchema:
        
        lead = await cls.get_by_id(lead_id, session)

        if not lead:
            raise ValueError("Lead not found")

        old_status = LeadStatus(lead.status)

        new_status = LeadStatus.next_status(old_status)
        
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
    

    @classmethod
    async def create(
        cls,
        obj_in: LeadCreateSchema,
        session: SessionDependency
    ) -> Leads:
        
        new_lead = Leads.model_validate(obj_in)
        session.add(new_lead)
        await session.flush()
        
        # Create initial lifecycle record
        lifecycle = LeadLifeCycle(
            lead_id=new_lead.id,
            old_status=None,
            new_status=new_lead.status
        )
        session.add(lifecycle)
        
        await session.commit()
        await session.refresh(new_lead)
        return new_lead
    



class LeadLifeCycleService(BaseService[LeadLifeCycle, LeadLifeCycleCreateSchema, LeadLifeCycleUpdateSchema]):
    model = LeadLifeCycle
    

