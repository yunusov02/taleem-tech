from fastapi import APIRouter

from src.apps.hr.routes import attendances as AttendanceRouter
from src.apps.hr.routes import branchemployees as BranchEmployeesRouter
from src.apps.hr.routes import workdays as WorkDaysRouter
from src.apps.payments.payment.routes import payments as PaymentRouter
from src.apps.auth.routes import router as AuthRouter
from src.apps.branch.routes import router as BranchRouter
from src.apps.centre.routes import router as CentreRouter
from src.apps.course.routes import router as CourseRouter
from src.apps.finance.routes import expenses as ExpenseRouter
from src.apps.finance.routes import invoices as InvoiceRouter
from src.apps.finance.routes import salaries as SalaryRouter
from src.apps.group.groups.routes import groups as GroupRouter
from src.apps.group.studentgroup.routes import studentgroups as StudentGroupRouter
from src.apps.lessons.routes import lessonrouter as LessonRouter
from src.apps.marketing.routes import leads as LeadRouter
from src.apps.room.routes import router as RoomRouter
from src.apps.student.routes import studentrouter as StudentRouter
from src.apps.users.routes import router as UserRouter

VERSION = "v1"

API_PREFIX = f"/api/{VERSION}"


api_router = APIRouter()


# CORE
api_router.include_router(
    CentreRouter, prefix=f"{API_PREFIX}/centres", tags=["Centres"]
)
api_router.include_router(
    BranchRouter, prefix=f"{API_PREFIX}/branchs", tags=["Branchs"]
)
api_router.include_router(RoomRouter, prefix=f"{API_PREFIX}/rooms", tags=["Rooms"])
api_router.include_router(CourseRouter, prefix=f"{API_PREFIX}/courses", tags=["Course"])

# USERS & AUTH
api_router.include_router(UserRouter, prefix=f"{API_PREFIX}/users", tags=["Users"])
api_router.include_router(AuthRouter, prefix=f"{API_PREFIX}/auth", tags=["Auth"])

# STUDENTS & GROUPS
api_router.include_router(
    StudentRouter, prefix=f"{API_PREFIX}/students", tags=["Student"]
)
api_router.include_router(GroupRouter, prefix=f"{API_PREFIX}/groups", tags=["Groups"])
api_router.include_router(
    StudentGroupRouter, prefix=f"{API_PREFIX}/studentgroup", tags=["Studentgroups"]
)
api_router.include_router(
    PaymentRouter, prefix=f"{API_PREFIX}/payments", tags=["Payments"]
)
api_router.include_router(
    LessonRouter, prefix=f"{API_PREFIX}/lessons", tags=["Lessons"]
)

# MARKETING
api_router.include_router(LeadRouter, prefix=f"{API_PREFIX}/leads", tags=["Leads"])

# FINANCE
api_router.include_router(
    InvoiceRouter, prefix=f"{API_PREFIX}/invoices", tags=["Invoices"]
)
api_router.include_router(
    SalaryRouter, prefix=f"{API_PREFIX}/salaries", tags=["Salaries"]
)
api_router.include_router(
    ExpenseRouter, prefix=f"{API_PREFIX}/expenses", tags=["Expenses"]
)

# HR
api_router.include_router(
    BranchEmployeesRouter, prefix=f"{API_PREFIX}/employees", tags=["Branch Employees"]
)
api_router.include_router(WorkDaysRouter, prefix=f"{API_PREFIX}/workdays", tags=["HR"])
api_router.include_router(
    AttendanceRouter, prefix=f"{API_PREFIX}/attendances", tags=["HR"]
)
