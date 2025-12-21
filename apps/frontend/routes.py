from fastapi import APIRouter

from .views.auth import auth as auth_router
from .views.groups import groups as group_router
from .views.students import student_router
from .views.payments import payment_router
from .views.users import users as user_router
from .views.debtors import debtors_router
from .views.timetable import timetable_router
from .views.hr import hr_router
from .views.branchs import branch_router
from .views.courses import course_router
from .views.rooms import room_router
from .views.studentgroups import studentgroup_router
from .views.attendance import attendance_router
from .views.leads import lead_router
from .views.finance import finance_router
from .views.salaries import salary_router


views_router = APIRouter()

views_router.include_router(auth_router)

# CORE
views_router.include_router(branch_router, prefix="/branchs")
views_router.include_router(course_router, prefix="/courses")
views_router.include_router(room_router, prefix="/rooms")

views_router.include_router(student_router, prefix="/students")
views_router.include_router(group_router, prefix="/groups")
views_router.include_router(studentgroup_router, prefix="/studentgroups")

views_router.include_router(payment_router, prefix="/payments")
views_router.include_router(user_router)
views_router.include_router(debtors_router)
views_router.include_router(timetable_router)
views_router.include_router(hr_router)
views_router.include_router(attendance_router, prefix="/attendance")
views_router.include_router(lead_router, prefix="/leads")
views_router.include_router(finance_router, prefix="/finance")
views_router.include_router(salary_router, prefix="/salaries")