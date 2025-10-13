from fastapi import APIRouter

from apps.centre.routes import router as CentreRouter
from apps.branch.routes import router as BranchRouter
from apps.room.routes import router as RoomRouter
from apps.course.routes import router as CourseRouter
from apps.student.routes import studentrouter as StudentRouter
from apps.student.routes import studentInfoRouter as StundentInfoRouter
from apps.users.routes import router as UserRouter
from apps.auth.routes import router as AuthRouter
from apps.group.routes.groups import (
    groups as GroupRouter,
    group_times as GroupTimeRouter
)

from apps.group.routes.studentgroup import (
    studentgroups as StudentGroupRouter
)

from apps.lessons.routes import lessonrouter as LessonRouter

from apps.marketing.routes import leads as LeadRouter
from apps.finance.routes import (
    invoices as InvoiceRouter,
    salaries as SalaryRouter
)

from apps.hr.routes import (
    branchemployees as BranchEmployeesRouter,
    workdays as WorkDaysRouter,
    attendances as AttendanceRouter
)


VERSION = "v1"

API_PREFIX = f"/api/{VERSION}"



api_router = APIRouter(
    # openapi_url="/openapi.json,
    # docs_url="/docs",         
)

api_router.include_router(CentreRouter, prefix=f"{API_PREFIX}/centres", tags=["Centres"])
api_router.include_router(BranchRouter, prefix=f"{API_PREFIX}/branchs", tags=["Branchs"])
api_router.include_router(RoomRouter, prefix=f"{API_PREFIX}/rooms", tags=["Rooms"])
api_router.include_router(CourseRouter, prefix=f"{API_PREFIX}/courses", tags=["Course"])

api_router.include_router(UserRouter, prefix=f"{API_PREFIX}/users", tags=["Users"])
api_router.include_router(AuthRouter, prefix=f"{API_PREFIX}/auth", tags=["Auth"])

api_router.include_router(StudentRouter, prefix=f"{API_PREFIX}/students", tags=["Student"])
api_router.include_router(StundentInfoRouter, prefix=f"{API_PREFIX}/studentinfo", tags=["StudentInfo"])
api_router.include_router(GroupRouter, prefix=f"{API_PREFIX}/groups", tags=["Groups"])
api_router.include_router(GroupTimeRouter, prefix=f"{API_PREFIX}/grouptimes", tags=["GroupTimes"])
api_router.include_router(StudentGroupRouter, prefix=f"{API_PREFIX}/studentgroup", tags=["Studentgroups"])

api_router.include_router(LessonRouter, prefix=f"{API_PREFIX}/lessons", tags=["Lessons"])

api_router.include_router(LeadRouter, prefix=f"{API_PREFIX}/leads", tags=['Leads'])

api_router.include_router(InvoiceRouter, prefix=f"{API_PREFIX}/invoices", tags=['Invoices'])
api_router.include_router(SalaryRouter, prefix=f"{API_PREFIX}/salaries", tags=['Salaries'])
api_router.include_router(BranchEmployeesRouter, prefix=f"{API_PREFIX}/employees", tags=['Employees'])
api_router.include_router(WorkDaysRouter, prefix=f"{API_PREFIX}/workdays", tags=['Workdays'])
api_router.include_router(AttendanceRouter, prefix=f"{API_PREFIX}/attendances", tags=['Attendances'])


