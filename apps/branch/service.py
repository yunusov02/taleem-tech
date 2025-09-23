from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError

from .models import Branch
from .schemas import BranchCreateSchema, BranchReadSchema, BranchUpdateSchema

from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.db.commands import custom_select, custom_delete, custom_update


class BranchService:

    @classmethod
    async def get_all_branchs(
        cls, 
        session: SessionDependency, 
        commons: CommonParametersDependency
    ) -> list[Branch]:

        statement = custom_select(Branch, commons)
        branchs = await session.exec(statement)
        return branchs.all()


    @classmethod
    async def get_branch_by_id(
        cls, 
        branch_id: str, 
        session: SessionDependency
    ) -> Branch | None:

        statement = custom_select(Branch, None, Branch.id == branch_id)
        branch = await session.exec(statement)
        return branch.first()
    

    @classmethod
    async def get_all_branchs_by_centre(
        cls, 
        centre_id: str, 
        session: SessionDependency, 
        commons: CommonParametersDependency
    ) -> list[Branch] | None:
        
        statement = custom_select(Branch, commons, Branch.centre_id==centre_id)
        branchs = await session.exec(statement)
        return branchs.all()


    @classmethod
    async def create_branch(
        cls, 
        branch_data: BranchCreateSchema, 
        session: SessionDependency
        ) -> Branch:  
        branch_data_dict = branch_data.model_dump()

        new_branch = Branch(**branch_data_dict)

        try:
            session.add(new_branch)
            await session.commit()
            await session.refresh(new_branch)
        except IntegrityError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Branch name should be UNIQUE"
            )
        
        return new_branch


    @classmethod
    async def update_branch(
        cls, 
        branch_id: str, 
        branch_data: BranchUpdateSchema, 
        session: SessionDependency
    ) -> Branch | None:

        branch_to_update = await cls.get_branch_by_id(branch_id, session)

        if branch_to_update is None:
            return None
        
        for key, value in branch_data.model_dump().items():
            setattr(branch_to_update, key, value)

        custom_update(branch_to_update)
        await session.commit()

        return branch_to_update

        
    @classmethod
    async def delete_branch(
        cls, 
        branch_id: str, 
        session: SessionDependency
    
    ) -> dict | None:

        branch_to_delete = await cls.get_branch_by_id(branch_id, session)
        
        if branch_to_delete is None:
            return None

        custom_delete(branch_to_delete) 
        await session.commit()

        return {}

