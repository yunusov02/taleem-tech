from typing import List
from datetime import datetime
from sqlmodel import select, func
from apps.branch.models import Branch
from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.errors import ResourceNotFound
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
        lead_status: LeadStatus | None = None,
        active: bool = True # only non-invalid and non-lost leads
    ) -> List[LeadReadSchema]:
        
        statement = select(Leads).where(
            cls.model.branch_id == branch_id,
            cls.model.deleted_at.is_(None),
        )

        if commons.q:
            statement = statement.where(cls.model.name.ilike(f"%{commons.q}%"))

        if lead_status is not None:
            statement = statement.where(cls.model.status == lead_status)

        if active:
            statement = statement.where(
                cls.model.invalid.is_(False),
                cls.model.lost.is_(False),
            )

        statement = (
            statement
            .order_by(func.coalesce(cls.model.updated_at, cls.model.created_at).desc())
            .offset(commons.skip)
            .limit(commons.limit)
        )

        leads = await session.exec(statement)

        return leads.all()

    @classmethod
    async def get_centre_leads(
        cls,
        centre_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
        lead_status: LeadStatus | None = None,
        active: bool = True # only non-invalid and non-lost leads
    ) -> List[LeadReadSchema]:
        

        statement = (
            select(Leads)
            .join(Branch, Leads.branch_id == Branch.id)
            .where(
                Branch.centre_id == centre_id,
                cls.model.deleted_at.is_(None),
            )
        )

        if commons.q:
            statement = statement.where(cls.model.name.ilike(f'{commons.q}'))

        if lead_status is not None:
            statement = statement.where(cls.model.status == lead_status)

        if active:
            statement = statement.where(
                cls.model.invalid.is_(False),
                cls.model.lost.is_(False),
            )

        statement = (
            statement
            .order_by(func.coalesce(cls.model.updated_at, cls.model.created_at).desc())
            .offset(commons.skip)
            .limit(commons.limit)
        )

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
            raise ResourceNotFound("Lead")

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
        lead.updated_at = datetime.now()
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
            old_status=LeadStatus.NEW,
            new_status=LeadStatus.NEW
        )
        session.add(lifecycle)
        
        await session.commit()
        await session.refresh(new_lead)
        return new_lead
    

    @classmethod
    async def invalid_lead(
        cls,
        lead_id: str,
        session: SessionDependency
    ) -> LeadReadSchema:
        
        lead = await cls.get_by_id(lead_id, session)

        if not lead:
            raise ValueError("Lead not found")

        if lead.lost:
            raise ValueError("Cannot mark a lost lead as invalid")
        
        lead.invalid = True
        session.add(lead)
        
        await session.commit()
        await session.refresh(lead)

        return lead
    
    @classmethod
    async def lose_lead(
        cls,
        lead_id: str,
        session: SessionDependency
    ) -> LeadReadSchema:
        
        lead = await cls.get_by_id(lead_id, session)

        if not lead:
            raise ValueError("Lead not found")
        
        if lead.invalid:
            raise ValueError("Cannot mark an invalid lead as lost")

        lead.lost = True
        session.add(lead)
        
        await session.commit()
        await session.refresh(lead)

        return lead
    

    @classmethod
    async def lead_converted_source(
        cls,
        branch_id: str,
        session: SessionDependency
    ) -> dict[str, int]:
        
        source_counts = {}
        
        statement = (
            select(cls.model.source, func.count(cls.model.id))
            .where(cls.model.status == LeadStatus.CONVERTED)
            .where(cls.model.branch_id == branch_id)
            .where(cls.model.deleted_at == None)
            .group_by(cls.model.source)
        )

        results = await session.exec(statement)

        for source, count in results.all():
            source_counts[source] = count

        return source_counts


class LeadLifeCycleService(BaseService[LeadLifeCycle, LeadLifeCycleCreateSchema, LeadLifeCycleUpdateSchema]):
    model = LeadLifeCycle
    


    @classmethod
    async def get_lead_lifecycles(
        cls,
        lead_id: str,
        session: SessionDependency
    ) -> List[LeadLifeCycleReadSchema]:
        
        """
        (new, new) -> (new, contacted) -> (contacted, trial_booked) -> (trial_booked, trial_attended) -> (trial_attended, converted)
        """
        
        statement = (
            select(LeadLifeCycle)
            .where(cls.model.lead_id == lead_id)
            .order_by(cls.model.created_at)
        )

        lifecycles = await session.exec(statement)

        return lifecycles.all()
    

    @classmethod
    async def lead_funnel(
        cls,
        branch_id: str,
        session: SessionDependency,
        start_date: datetime | None = None,
        end_date: datetime | None = None
    ) -> dict[str, int]:

        funnel = {status.value: 0 for status in LeadStatus}
        
        for status in LeadStatus:
            # Count DISTINCT leads that have reached this status
            statement = (
                select(func.count(func.distinct(LeadLifeCycle.lead_id)))
                .join(Leads, LeadLifeCycle.lead_id == Leads.id)
                .where(Leads.branch_id == branch_id)
                .where(Leads.deleted_at == None)
                .where(Leads.invalid == False)
                .where(Leads.lost == False)
                .where(LeadLifeCycle.new_status == status)
            )

            result = await session.exec(statement)
            count = result.one()
            funnel[status.value] = count

        return funnel
    
