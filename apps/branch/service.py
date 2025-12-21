from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError

from apps.hr.models import BranchEmployees
from apps.hr.service import BranchEmployeesService
from apps.student.service import StudentService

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
        commons: CommonParametersDependency,
    ) -> list[Branch] | None:

        statement = custom_select(Branch, commons, Branch.centre_id == centre_id)
        branchs = await session.exec(statement)
        return branchs.all()
    

    @classmethod
    async def create(
        cls,
        branch_data: BranchCreateSchema,
        session: SessionDependency
    ):
        
        branchs = await cls.get_all_branchs_by_centre(branch_data.centre_id, session, None)

        if any(branch_data.name == br.name for br in branchs):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Branch with this name {branch_data.name} already exists"
            )
        
        branch = await super().create(branch_data, session)

        branchemployee = BranchEmployees(
            branch_id=str(branch.id),
            employee_id=str(branch_data.manager_id),
        )

        try:
            session.add(branchemployee)
            await session.commit()
        except IntegrityError:
            await session.rollback()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Manager is already assigned to another branch"
            )
        
        return branch



    @classmethod
    async def delete(
        cls,
        branch_id: str,
        session: SessionDependency
    ) -> bool:
        
        students = await StudentService.get_students_by_branch(branch_id, session, None, None)
    
        if len(students) > 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This branch has students"
            )
        
        return await super().delete(branch_id, session)
    


