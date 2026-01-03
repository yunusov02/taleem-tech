from datetime import datetime, timedelta
from sqlmodel import select
from fastapi import HTTPException, status

from src.apps.group.groups.models import Group
from src.apps.lessons.models import LessonStudents, Lessons
from src.apps.branch.models import Branch
from src.apps.hr.models import BranchEmployees
from src.apps.hr.service import BranchEmployeesService
from src.core.dependencies import CommonParametersDependency, SessionDependency
from src.core.errors import ResourceNotFound
from src.core.salary_calculator import SalaryCalculator
from src.core.service import BaseService
from src.core.types import ExpenseCategory, InvoiceTypes, SalaryTypes
from src.db.commands import custom_select

from .models import Expense, Invoice, Salary
from .schemas import (
    ExpenseCreateSchema,
    ExpenseReadSchema,
    ExpenseUpdateSchema,
    InvoiceCreateSchema,
    InvoiceReadSchema,
    InvoiceUpdateSchema,
    SalaryCreateSchema,
    SalaryDetailSchema,
    SalaryReadSchema,
    SalaryUpdateSchema,
)


class InvoiceService(BaseService[Invoice, InvoiceCreateSchema, InvoiceUpdateSchema]):
    model = Invoice

    @classmethod
    async def get_branch_invoices(
        cls,
        branch_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
        invoice_type: InvoiceTypes | None = None,
    ) -> list[InvoiceReadSchema] | None:

        statement = custom_select(
            Invoice,
            commons,
            Invoice.branch_id == branch_id,
            Invoice.type == invoice_type if invoice_type is not None else True,
        )

        invoices = await session.exec(statement)

        return invoices.all()

    @classmethod
    async def get_centre_invocies(
        cls,
        centre_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
        invoice_type: InvoiceTypes | None = None,
    ) -> list[InvoiceReadSchema] | None:

        statement = (
            custom_select(Invoice, commons)
            .join(Branch)
            .where(Branch.centre_id == centre_id)
            .where(Invoice.type == invoice_type if invoice_type is not None else True)
        )

        invoices = await session.exec(statement)

        return invoices.all()

    @classmethod
    async def update_status_invoice(
        cls, invoice_id: str, session: SessionDependency
    ) -> InvoiceReadSchema | None:

        invoice = await cls.get_by_id(invoice_id, session)
        if not invoice:
            raise ResourceNotFound("Invoice")

        invoice.approved = not invoice.approved

        invoice = await cls.update(invoice_id, invoice, session)

        return invoice


class SalaryService(BaseService[Salary, SalaryCreateSchema, SalaryUpdateSchema]):
    model = Salary


    @staticmethod
    async def checker(
        obj_in: SalaryCreateSchema | SalaryUpdateSchema,
        session: SessionDependency,
    ):
        branch_employee = (
            await BranchEmployeesService.get_branch_employee_by_user_and_branch(
                user_id=obj_in.employee_id, branch_id=obj_in.branch_id, session=session
            )
        )

        if not branch_employee:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Employee is not assigned to this branch",
            )
        
        salary_calculation = await SalaryCalculator.calculate_available_salary(
            user_id=obj_in.employee_id,
            branch_id=obj_in.branch_id,
            salary_type=branch_employee.salary_type,
            base_salary=branch_employee.base_salary,
            percentage=branch_employee.percentage,
            session=session,
        )

        available_salary = salary_calculation["available_salary"]

        if branch_employee.salary_type == SalaryTypes.FIXED:
            obj_in.amount = 0
        elif branch_employee.salary_type == SalaryTypes.PERCENTAGE:

            if available_salary == 0:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Don't give salary for 0 salary",
                )

            if obj_in.amount < available_salary:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Salary should be at least {available_salary}",
                )
            
        return obj_in
            

    @classmethod
    async def create(
        cls, obj_in: SalaryCreateSchema, session: SessionDependency
    ) -> Salary:

        obj_in = await cls.checker(obj_in, session)       

        salary = await super().create(obj_in, session)

        return salary
    

    @classmethod
    async def update(
        cls, obj_id: str,  obj_in: SalaryUpdateSchema, session: SessionDependency
    ) -> Salary:

        salary = await cls.get_by_id(obj_id, session)
        if not salary:
            raise ResourceNotFound("Salary")

        today = datetime.now().date()
        if salary.created_at.date() != today:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Salary can only be updated on the same day it was created.",
            )

        obj_in = await cls.checker(obj_in, session)

        salary = await super().update(obj_id, obj_in, session)

        return salary

    @classmethod
    async def get_salaries_by_branch_employee(
        cls, branch_employee_id: str, session: SessionDependency
    ) -> list[SalaryDetailSchema]:

        statement = (
            custom_select(Salary, None)
            .join(BranchEmployees, BranchEmployees.employee_id == Salary.employee_id)
            .where(BranchEmployees.id == branch_employee_id)
        )

        salaries = await session.exec(statement)

        return salaries.all()

    @classmethod
    async def get_salaries_by_user(
        cls, user_id: str, branch_id: str, session: SessionDependency
    ) -> list[SalaryReadSchema]:

        statement = (
            custom_select(Salary, None)
            .where(Salary.employee_id == user_id)
            .where(Salary.branch_id == branch_id)
            .limit(6)
        )

        salaries = await session.exec(statement)

        return salaries.all()

    @classmethod
    async def get_available_salary(
        cls, user_id: str, branch_id: str, session: SessionDependency
    ) -> dict[str, int]:

        branch_employee = (
            await BranchEmployeesService.get_branch_employee_by_user_and_branch(
                user_id, branch_id, session
            )
        )

        salary = await SalaryCalculator.calculate_available_salary(
            user_id=user_id,
            branch_id=branch_id,
            salary_type=branch_employee.salary_type,
            base_salary=branch_employee.base_salary,
            percentage=branch_employee.percentage,
            session=session,
        )

        return salary
    

    @classmethod
    async def pay_salaries(
        cls,
        session: SessionDependency,
    ) -> None:

        yesterday = datetime.now().date() - timedelta(days=1)
        yesterday_start = datetime.combine(yesterday, datetime.min.time())
        yesterday_end = datetime.combine(yesterday, datetime.max.time())

        salaries = await session.exec(
            select(Salary)
            .where(Salary.appr_emp == True)
            .where(Salary.appr_man == True)
            .where(Salary.created_at.between(yesterday_start, yesterday_end))
        )
        
        salaries = salaries.all()

        for salary in salaries:
            amount = salary.amount

            lesson_students = await session.exec(
                select(LessonStudents)
                .join(Lessons, Lessons.id == LessonStudents.lesson_id)
                .join(Group, Group.id == Lessons.group_id)
                .where(LessonStudents.amount > 0)
                .where(LessonStudents.paid == True)
                .where(LessonStudents.gived_teacher == False)
                .where(Group.branch_id == salary.branch_id)
                .where(Lessons.teacher_id == salary.employee_id)
                .order_by(Lessons.lesson_date)
            )
            lesson_students = lesson_students.all()

            for ls in lesson_students:
                if amount >= ls.amount:
                    amount -= ls.amount
                    ls.gived_teacher = True
                    session.add(ls)
                else:
                    break

        await session.commit()


        print("Salaries paid successfully.")


class ExpenseService(BaseService[Expense, ExpenseCreateSchema, ExpenseUpdateSchema]):
    model = Expense

    @classmethod
    async def get_branch_expenses(
        cls,
        branch_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
        expense_type: ExpenseCategory | None = None,
    ) -> list[ExpenseReadSchema] | None:

        statement = (
            custom_select(Expense, commons)
            .where(Expense.branch_id == branch_id)
            .where(
                Expense.category == expense_type if expense_type is not None else True
            )
        )

        expenses = await session.exec(statement)

        return expenses.all()

    @classmethod
    async def get_centre_expenses(
        cls,
        centre_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
        expense_type: ExpenseCategory | None = None,
    ) -> list[ExpenseReadSchema] | None:

        statement = (
            custom_select(Expense, commons)
            .join(Branch)
            .where(Branch.centre_id == centre_id)
            .where(
                Expense.category == expense_type if expense_type is not None else True
            )
        )

        expenses = await session.exec(statement)

        return expenses.all()

    @classmethod
    async def toggle_expense_active(
        cls, expense_id: str, session: SessionDependency
    ) -> ExpenseReadSchema | None:

        expense = await cls.get_by_id(expense_id, session)
        if not expense:
            raise ResourceNotFound("Expense")

        expense.active = not expense.active

        expense = await cls.update(expense_id, expense, session)

        return expense
