from fastapi import HTTPException
from apps.db.commands import custom_select
from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.service import BaseService

from apps.group.studentgroup.models import (
    StudentGroup, 
    DiscountStudentGroup
)

from apps.group.studentgroup.schemas import (
    StudentGroupCreateSchema,
    StudentGroupReadSchema,
    StudentGroupUpdateSchema,

    StudentGroupOnlyReadSchema,

    DiscountStudentGroupCreateSchema,
    DiscountStudentGroupReadSchema,
    DiscountStudentGroupUpdateSchema
)

class StudentGroupService(
    BaseService[
        StudentGroup,
        StudentGroupCreateSchema,
        StudentGroupUpdateSchema
    ]
):
    model = StudentGroup


    @classmethod
    async def get_group_students(
        cls,
        group_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency
    ) -> list[StudentGroup]:
        
        statement = custom_select(StudentGroup, commons, StudentGroup.group_id == group_id)
        studentgroups = await session.exec(statement)
        return studentgroups.all()
    

    @classmethod
    async def get_student_groups(
        cls,
        student_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency
    ) -> list[StudentGroup]:
        
        statement = custom_select(StudentGroup, commons, StudentGroup.student_id == student_id)
        studentgroups = await session.exec(statement)
        
        return studentgroups.all()
    
    @classmethod
    async def create(
        cls,
        obj_in: StudentGroupCreateSchema,
        session: SessionDependency
    ) -> StudentGroup:
        
        statement = custom_select(
            StudentGroup,
            None,
            StudentGroup.student_id == obj_in.student_id,
            StudentGroup.group_id == obj_in.group_id
        )
        existing = await session.exec(statement)
        if existing.first() is not None:
            raise HTTPException(
                status_code=400,
                detail="Student is already in this group"
            )

        new_studentgroup = StudentGroup.model_validate(obj_in)
        session.add(new_studentgroup)
        await session.commit()
        await session.refresh(new_studentgroup)
        return new_studentgroup
    
        
        


class DiscountStudentGroupService(
    BaseService[
        DiscountStudentGroup,
        DiscountStudentGroupCreateSchema,
        DiscountStudentGroupUpdateSchema
    ]
):
    model = DiscountStudentGroup

