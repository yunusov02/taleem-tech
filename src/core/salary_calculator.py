from sqlmodel import func, select

from src.apps.group.groups.models import Group
from src.apps.lessons.models import Lessons, LessonStudents
from src.core.dependencies import SessionDependency
from src.core.types import SalaryTypes


class SalaryCalculator:

    @classmethod
    async def calculate_salary_by_type(
        cls, user_id: str, branch_id: str, paid: bool, session: SessionDependency
    ) -> int:

        statement = (
            select(func.coalesce(func.sum(LessonStudents.amount), 0))
            .select_from(LessonStudents)
            .join(Lessons, Lessons.id == LessonStudents.lesson_id)
            .join(Group, Lessons.group_id == Group.id)
            .where(Group.branch_id == branch_id)
            .where(Lessons.teacher_id == user_id)
            .where(Lessons.bonus == False)
            .where(LessonStudents.gived_teacher == False)
            .where(LessonStudents.paid == paid)
        )

        total = await session.exec(statement)
        total = total.one()
        return int(total)

    @classmethod
    async def calculate_available_salary(
        cls,
        user_id: str,
        branch_id: str,
        salary_type: SalaryTypes,
        base_salary: int,
        percentage: int,
        session: SessionDependency,
    ) -> dict[str, int]:

        students_paid = await cls.calculate_salary_by_type(
            user_id, branch_id, True, session
        )
        students_unpaid = await cls.calculate_salary_by_type(
            user_id, branch_id, False, session
        )
        available_salary = 0

        if salary_type == SalaryTypes.PERCENTAGE and percentage >= 0:
            available_salary = int((students_paid or 0) * (percentage / 100))
        elif salary_type == SalaryTypes.FIXED:
            available_salary = int(base_salary)

        return {
            "students_paid": students_paid,
            "students_unpaid": students_unpaid,
            "available_salary": available_salary,
        }
