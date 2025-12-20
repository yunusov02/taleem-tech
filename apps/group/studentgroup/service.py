from fastapi import HTTPException
from sqlmodel import func, select, or_
from sqlalchemy.orm import selectinload
from apps.db.commands import custom_delete, custom_select
from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.errors import ResourceNotFound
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
    async def get_group_students_active(
        cls,
        group_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency
    ) -> list[StudentGroup]:
        
        statement = (
            custom_select(StudentGroup, commons)
            .options(selectinload(StudentGroup.student))
            .where(StudentGroup.group_id == group_id)
            .where(StudentGroup.active == True)
        )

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
    
    
    @classmethod
    async def freeze_studentgroup(
        cls,
        studentgroup_id: str,
        session: SessionDependency
    ) -> StudentGroup:
        
        studentgroup = await cls.get_by_id(studentgroup_id, session)
        if not studentgroup:
            raise HTTPException(
                status_code=404,
                detail="StudentGroup not found"
            )
        
        studentgroup.active = not studentgroup.active
        session.add(studentgroup)
        await session.commit()
        await session.refresh(studentgroup)
        return studentgroup
    

    @classmethod
    async def delete(
        cls,
        studentgroup_id: str,
        session: SessionDependency
    ):
        
        studentgroup = await cls.get_by_id(studentgroup_id, session)
        if not studentgroup:
            raise ResourceNotFound("StudentGroup")
        
        print(studentgroup.student_id)
        print(studentgroup.group_id)
        
        discount = await DiscountStudentGroupService.get_discount_student_and_group(
            studentgroup.student_id,
            studentgroup.group_id,
            session
        )
        
        if discount:
            await DiscountStudentGroupService.delete(discount.id, session)

        custom_delete(studentgroup)
        session.add(studentgroup)
        await session.commit()


class DiscountStudentGroupService(
    BaseService[
        DiscountStudentGroup,
        DiscountStudentGroupCreateSchema,
        DiscountStudentGroupUpdateSchema
    ]
):
    model = DiscountStudentGroup

    @classmethod
    async def create(
        cls,
        obj_in: DiscountStudentGroupCreateSchema,
        session: SessionDependency
    ) -> DiscountStudentGroup:
        
        statement = custom_select(
            DiscountStudentGroup,
            None,
            DiscountStudentGroup.studentgroup_id == obj_in.studentgroup_id
        )

        existing = await session.exec(statement)
        if existing.first() is not None:
            raise HTTPException(
                status_code=400,
                detail="Discount for this student group already exists"
            )

        return await super().create(obj_in, session)
    

    @classmethod
    async def get_discount_student_and_group(
        cls,
        student_id: str,
        group_id: str,
        session: SessionDependency
    ) -> DiscountStudentGroup | None:
                
        statement = (
            custom_select(DiscountStudentGroup, None)
            .join(StudentGroup, DiscountStudentGroup.studentgroup_id == StudentGroup.id)
            .where(StudentGroup.student_id == student_id)
            .where(StudentGroup.group_id == group_id)
            .where(or_(DiscountStudentGroup.end_time == None, DiscountStudentGroup.end_time > func.now()))
            .where(or_(DiscountStudentGroup.start_time == None, DiscountStudentGroup.start_time <= func.now()))
        )

        discount = await session.exec(statement)
        return discount.first()
