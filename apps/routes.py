from fastapi import APIRouter, Depends

from apps.centre.routes import router as CentreRouter
from apps.branch.routes import router as BranchRouter
from apps.room.routes import router as RoomRouter
from apps.course.routes import router as CourseRouter
from apps.student.routes import studentrouter as StudentRouter
from apps.users.routes import router as UserRouter
from apps.auth.routes import public_router as PublicAuthRouter, router as AuthRouter
from apps.auth.utils import get_current_active_user
from apps.group.groups.routes import groups as GroupRouter
from apps.group.studentgroup.routes import studentgroups as StudentGroupRouter
from apps.lessons.routes import lessonrouter as LessonRouter
from apps.marketing.routes import leads as LeadRouter
from apps.finance.routes import (
    invoices as InvoiceRouter, 
    salaries as SalaryRouter,
    expenses as ExpenseRouter,
)

from apps.hr.routes import (
    branchemployees as BranchEmployeesRouter,
    workdays as WorkDaysRouter,
    attendances as AttendanceRouter,
)

from apps.payments.payment.routes import payments as PaymentRouter

VERSION = "v1"

API_PREFIX = f"/api/{VERSION}"


# Endpoints without a token. tests/routes.py lists every one of them.
public_api_router = APIRouter()
public_api_router.include_router(PublicAuthRouter, prefix=f"{API_PREFIX}/auth", tags=["Auth"])

# Everything else requires a valid token, including endpoints added later.
api_router = APIRouter(dependencies=[Depends(get_current_active_user)])


# CORE
api_router.include_router(CentreRouter, prefix=f"{API_PREFIX}/centres", tags=["Centres"])
api_router.include_router(BranchRouter, prefix=f"{API_PREFIX}/branchs", tags=["Branchs"])
api_router.include_router(RoomRouter, prefix=f"{API_PREFIX}/rooms", tags=["Rooms"])
api_router.include_router(CourseRouter, prefix=f"{API_PREFIX}/courses", tags=["Course"])

# USERS & AUTH
api_router.include_router(UserRouter, prefix=f"{API_PREFIX}/users", tags=["Users"])
api_router.include_router(AuthRouter, prefix=f"{API_PREFIX}/auth", tags=["Auth"])

# STUDENTS & GROUPS
api_router.include_router(StudentRouter, prefix=f"{API_PREFIX}/students", tags=["Student"])
api_router.include_router(GroupRouter, prefix=f"{API_PREFIX}/groups", tags=["Groups"])
api_router.include_router(StudentGroupRouter, prefix=f"{API_PREFIX}/studentgroup", tags=["Studentgroups"])
api_router.include_router(PaymentRouter, prefix=f"{API_PREFIX}/payments", tags=["Payments"])
api_router.include_router(LessonRouter, prefix=f"{API_PREFIX}/lessons", tags=["Lessons"])

# MARKETING
api_router.include_router(LeadRouter, prefix=f"{API_PREFIX}/leads", tags=["Leads"])

# FINANCE
api_router.include_router(InvoiceRouter, prefix=f"{API_PREFIX}/invoices", tags=["Invoices"])
api_router.include_router(SalaryRouter, prefix=f"{API_PREFIX}/salaries", tags=["Salaries"])
api_router.include_router(ExpenseRouter, prefix=f"{API_PREFIX}/expenses", tags=["Expenses"])

# HR
api_router.include_router(BranchEmployeesRouter, prefix=f"{API_PREFIX}/employees", tags=["Branch Employees"])
api_router.include_router(WorkDaysRouter, prefix=f"{API_PREFIX}/workdays", tags=["HR"])
api_router.include_router(AttendanceRouter, prefix=f"{API_PREFIX}/attendances", tags=["HR"])



