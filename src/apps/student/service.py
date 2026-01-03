from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import func, or_, select

from src.apps.branch.models import Branch
from src.apps.group.studentgroup.service import StudentGroupService
from src.apps.lessons.models import LessonStudents
from src.core.dependencies import CommonParametersDependency, SessionDependency
from src.core.errors import ResourceNotFound
from src.core.service import BaseService
from src.core.types import StudentType
from src.db.commands import custom_delete, custom_select, custom_update

from .models import Student, StudentInfo
from .schemas import (
    StudentCreateSchema,
    StudentInfoCreateSchema,
    StudentInfoReadSchema,
    StudentInfoUpdateSchema,
    StudentReadSchema,
    StudentUpdateSchema,
)


class StudentService(BaseService[Student, StudentCreateSchema, StudentUpdateSchema]):

    model = Student

    @classmethod
    async def get_students_by_branch(
        cls,
        branch_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
        status: StudentType | None,
    ) -> list[Student] | None:

        statement = custom_select(
            Student,
            commons,
            Student.branch_id == branch_id,
            Student.status == status if status is not None else True,
        )

        students = await session.exec(statement)
        return students.all()

    @classmethod
    async def get_students_by_centre(
        cls,
        centre_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
        status: StudentType | None,
    ) -> list[Student] | None:

        statement = (
            custom_select(Student, commons)
            .join(Branch)
            .where(Branch.centre_id == centre_id)
            .where(Student.status == status if status is not None else True)
        )

        students = await session.exec(statement)
        return students.all()

    @classmethod
    async def get_debtor_students_by_branch(
        cls, branch_id, session: SessionDependency, commons: CommonParametersDependency
    ) -> list[Student] | None:

        statement = (
            select(Student, func.sum(LessonStudents.amount).label("amount"))
            .join(LessonStudents, LessonStudents.student_id == Student.id)
            .where(
                or_(
                    Student.first_name.ilike(f"{commons.q}"),
                    Student.last_name.ilike(f"{commons.q}"),
                )
                if commons.q
                else True
            )
            .where(LessonStudents.paid == False)
            .where(Student.branch_id == branch_id)
            .group_by(Student.id)
            .having(func.sum(LessonStudents.amount) > 0)
            .offset(commons.skip)
            .limit(commons.limit)
        )

        debtors = await session.exec(statement)
        return debtors.all()

    @classmethod
    async def get_debtor_students_by_centre(
        cls,
        centre_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
    ) -> list[Student] | None:

        statement = (
            select(Student, func.sum(LessonStudents.amount).label("amount"))
            .join(Branch)
            .join(LessonStudents, LessonStudents.student_id == Student.id)
            .where(
                or_(
                    Student.first_name.ilike(f"{commons.q}"),
                    Student.last_name.ilike(f"{commons.q}"),
                )
                if commons.q
                else True
            )
            .where(Branch.centre_id == centre_id)
            .where(LessonStudents.paid == False)
            .group_by(Student.id)
            .having(func.sum(LessonStudents.amount) > 0)
            .offset(commons.skip)
            .limit(commons.limit)
        )

        debtors = await session.exec(statement)

        return debtors.all()

    @classmethod
    async def delete(cls, student_id: str, session: SessionDependency):

        student = await cls.get_by_id(student_id, session)

        if not student:
            raise ResourceNotFound("Student")

        studentgroups = await StudentGroupService.get_student_groups(
            student_id, session, None
        )

        if studentgroups:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot delete student with existing student groups. Please remove the student from all groups first.",
            )

            # for sgr in studentgroups:
            #     # custom_delete(sgr)
            #     custom_delete(sgr)
            #     session.add(sgr)

        custom_delete(student)
        session.add(student)

        await session.commit()

        return True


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
