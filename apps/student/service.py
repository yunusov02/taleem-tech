from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import select

from apps.branch.models import Branch
from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.db.commands import custom_select, custom_delete, custom_update
from apps.service import BaseService

from .models import Student, StudentInfo
from .schemas import (
    StudentCreateSchema,
    StudentUpdateSchema,
    StudentReadSchema,
    StudentInfoCreateSchema,
    StudentInfoUpdateSchema,
    StudentInfoReadSchema,
)


class StudentService(BaseService[Student, StudentCreateSchema, StudentUpdateSchema]):

    model = Student

    @classmethod
    async def get_students_by_branch(
        cls,
        branch_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
        status: str | None = 'all'
    ) -> list[Student] | None:

        statement = custom_select(
            Student, 
            commons, 
            Student.branch_id == branch_id,
            Student.status == status if status != 'all' else True
        )

        students = await session.exec(statement)
        return students.all()

    @classmethod
    async def get_students_by_centre(
        cls,
        centre: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
        status: str | None = 'all'
    ) -> list[Student] | None:
        
        if status is None:
            status = 'all'
        
        statement = (
            custom_select(Student, commons)
            .join(Branch)
            .where(Branch.centre_id == centre)
            .where(Student.status == status if status != 'all' else True) 
        )

        students = await session.exec(statement)
        return students.all()
    

    @classmethod
    async def get_debtor_students_by_branch(
        cls,
        branch_id,
        session: SessionDependency,
        commons: CommonParametersDependency
    ) -> list[Student] | None:
        
        statement = custom_select(
            Student,
            commons, 
            Student.balance <= 0,
            Student.branch_id == branch_id
        )

        debtors = await session.exec(statement)
        return debtors.all()
    
    
    @classmethod
    async def get_debtor_students_by_centre(
        cls,
        centre_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency
    ) -> list[Student] | None:
        
        statement = (
            custom_select(Student, commons)
            .join(Branch)
            .where(Branch.centre_id == centre_id)
            .where(Student.balance <= 0) 
        )

        debtors = await session.exec(statement)

        return debtors.all()



class StudentInfoService(
    BaseService[StudentInfo, StudentInfoCreateSchema, StudentInfoUpdateSchema]
):
    model = StudentInfo

    @classmethod
    async def get_student_info(
        cls, student_id: str, session: SessionDependency
    ) -> StudentInfo | None:

        statement = select(StudentInfo).where(StudentInfo.student_id == student_id)
        studentinfo = await session.exec(statement)
        return studentinfo.first()
