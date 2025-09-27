from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError

from .models import Branch
from .schemas import BranchCreateSchema, BranchReadSchema, BranchUpdateSchema

from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.db.commands import custom_select, custom_delete, custom_update
from apps.service import BaseService

class BranchService(BaseService[Branch, BranchCreateSchema, BranchUpdateSchema]):
    model = Branch  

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

