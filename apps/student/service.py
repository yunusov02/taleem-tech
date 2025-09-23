from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import select

from apps.branch.models import Branch
from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.db.commands import custom_select, custom_delete, custom_update

from .models import Student, StudentInfo
from .schemas import (
    StudentCreateSchema, 
    StudentUpdateSchema, 
    StudentReadSchema,
    
    StudentInfoCreateSchema,
    StudentInfoUpdateSchema,
    StudentInfoReadSchema
)

class StudentService:

    @classmethod
    async def get_students_by_branch(
        cls, 
        branch_id: str, 
        session: SessionDependency, 
        commons: CommonParametersDependency
    ) -> list[Student] | None:
        
        statement = custom_select(Student, commons, Student.branch_id == branch_id)
        students = await session.exec(statement)
        return students.all()
    
    @classmethod
    async def get_students_by_centre(
        cls, 
        centre: str, 
        session: SessionDependency, 
        commons: CommonParametersDependency
    ) -> list[Student] | None:
        
        statement = custom_select(Student, commons).join(Branch).where(Branch.centre_id == centre)
        students = await session.exec(statement)
        return students.all()

    @classmethod
    async def get_student_by_id(
        cls, 
        student_id: str, 
        session: SessionDependency
    ) -> Student | None:
        statement = custom_select(Student, None, Student.id == student_id)
        student = await session.exec(statement)
        return student.first()
    
    
    @classmethod
    async def create_student(
        cls, 
        student_data: StudentCreateSchema, 
        session: SessionDependency
    ) -> Student | None:
        student_data_dict = student_data.model_dump()

        new_student = Student(**student_data_dict)

        try:
            session.add(new_student)
            await session.commit()
            await session.refresh(new_student)
        except IntegrityError:
            raise HTTPException(
                detail="There was an error while creating student",
                status_code=status.HTTP_400_BAD_REQUEST
            )
        
        return new_student
    
    
    @classmethod
    async def update_student(
        cls, 
        student_id: str, 
        student_data: StudentUpdateSchema, 
        session: SessionDependency
    ) -> Student | None:

        student_to_update = await cls.get_student_by_id(student_id, session)

        if student_to_update is None:
            return None

        student_data_dict = student_data.model_dump()

        for key, value, in student_data_dict.items():
            setattr(student_to_update, key, value)

        custom_update(student_to_update)
        await session.commit()

        return student_to_update        


    @classmethod
    async def delete_student(
        cls, 
        student_id: str, 
        session: SessionDependency
    ) -> dict | None:

        student_to_delete = await cls.get_student_by_id(student_id, session)

        if student_to_delete is None:
            return None
        
        custom_delete(student_to_delete)
        await session.commit()



class StudentInfoService:

    @classmethod
    async def get_student_info_by_id(
        cls, 
        student_info_id: str, 
        session: SessionDependency
    ) -> StudentInfo | None:
        
        statement = select(StudentInfo).where(StudentInfo.student_id == student_info_id)
        student_info = await session.exec(statement)
        return student_info.first()
    

    @classmethod
    async def create_student(
        cls,
        student_info_data: StudentInfoCreateSchema, 
        session: SessionDependency
    ) -> StudentInfo | None:
    
        student_data_dict = student_info_data.model_dump()

        new_student_info = StudentInfo(**student_data_dict)

        try:
            session.add(new_student_info)
            await session.commit()
            await session.refresh(new_student_info)
        except IntegrityError:
            raise HTTPException(
                detail="There was an error while creating student info",
                status_code=status.HTTP_400_BAD_REQUEST
            )
        
        return new_student_info
    

    @classmethod
    async def update_student_info(
        cls, 
        student_info_id: str, 
        student_data: StudentInfoUpdateSchema, 
        session: SessionDependency
    ) -> StudentInfo | None:

        student_info_to_update = await cls.get_student_info_by_id(student_info_id, session)

        if student_info_to_update is None:
            return None

        student_data_dict = student_data.model_dump()

        for key, value, in student_data_dict.items():
            setattr(student_info_to_update, key, value)

        await session.commit()

        return student_info_to_update        

