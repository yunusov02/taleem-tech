from fastapi import APIRouter, Depends

import apps.models  # noqa: F401  (relationships refer to each other by name)
from apps.analytics.routes import analytics, reports
from apps.assistant.routes import assistant
from apps.audit.routes import router as audit
from apps.auth.role_routes import router as roles
from apps.auth.routes import public_router as public_auth
from apps.auth.routes import router as auth
from apps.auth.tenancy import get_tenant
from apps.branch.routes import router as branches
from apps.brand.routes import brand, domain
from apps.calls.routes import calls, phone_hook, phone_line
from apps.centre.routes import centre, custom_fields, logos
from apps.chat.routes import chats
from apps.coins.routes import coins, orders, pictures, prizes
from apps.course.routes import router as courses
from apps.dashboard.routes import router as dashboard
from apps.documents.routes import contract_template, contracts
from apps.door.routes import cards, links, screen
from apps.enrollment.routes import discount_rules, discounts, enrollments
from apps.family.access import get_family
from apps.family.routes import router as family
from apps.finance.routes import (
    cash_entries,
    cash_shifts,
    expense_templates,
    finance,
    my_pay,
    payrolls,
)
from apps.group.routes import group_times, groups, timetable, waitlist_entries
from apps.hiring.routes import candidates, vacancies
from apps.hiring.routes import forms as vacancy_forms
from apps.homes.routes import family_homes, homes, student_map
from apps.hr.routes import colleagues, salary_rules, staff, staff_attendance
from apps.imports.routes import router as imports
from apps.instalments.routes import instalments
from apps.lessons.routes import holidays
from apps.lessons.routes import router as lessons
from apps.marketing.applications import router as applications
from apps.marketing.routes import campaigns, lead_stages, lead_tasks, leads
from apps.messaging.routes import message_rules, messages, push_devices
from apps.monitoring import router as health
from apps.online.routes import online_payments, payment_providers, webhooks
from apps.open.routes import api_keys, centre_webhooks
from apps.payments.routes import ledger, payments
from apps.room.routes import router as rooms
from apps.site.routes import site, site_pictures
from apps.student.routes import router as students
from apps.study.routes import (
    certificate_checks,
    certificates,
    exams,
    group_certificates,
    lesson_study,
    materials,
    progress,
)
from apps.telegram.routes import router as telegram
from apps.work.routes import documents as staff_documents
from apps.work.routes import kpi, my_work, observations
from apps.work.routes import leaves as staff_leaves

API_PREFIX = "/api/v1"

# Endpoints without a token. tests/routes.py lists every one of them.
public_api_router = APIRouter(prefix=API_PREFIX)
public_api_router.include_router(public_auth, prefix="/auth", tags=["Auth"])
public_api_router.include_router(health, prefix="/health", tags=["Monitoring"])
public_api_router.include_router(applications, prefix="/applications", tags=["Landing"])
public_api_router.include_router(telegram, prefix="/telegram", tags=["Telegram"])
public_api_router.include_router(webhooks, prefix="/online")
public_api_router.include_router(phone_hook, prefix="/phone-hook")
public_api_router.include_router(
    vacancy_forms, prefix="/vacancy-forms", tags=["Hiring"]
)
public_api_router.include_router(brand, prefix="/brand", tags=["Centre"])
public_api_router.include_router(logos, prefix="/logos")
public_api_router.include_router(pictures, prefix="/prize-pictures")
public_api_router.include_router(site_pictures, prefix="/site-pictures")
public_api_router.include_router(
    certificate_checks, prefix="/certificate-checks", tags=["Study"]
)
public_api_router.include_router(screen, prefix="/doors", tags=["Door"])

# For students and parents, who have no account: another kind of token.
family_api_router = APIRouter(prefix=API_PREFIX, dependencies=[Depends(get_family)])
family_api_router.include_router(family, prefix="/family", tags=["Family"])
family_api_router.include_router(family_homes, prefix="/family", tags=["Family"])

# Everything else requires a valid token, including endpoints added later.
api_router = APIRouter(prefix=API_PREFIX, dependencies=[Depends(get_tenant)])

for path, router, tag in (
    ("/auth", auth, "Auth"),
    ("/dashboard", dashboard, "Dashboard"),
    ("/centre", centre, "Centre"),
    ("/centre/domain", domain, "Centre"),
    ("/site", site, "Site"),
    ("/custom-fields", custom_fields, "Centre"),
    ("/roles", roles, "Centre"),
    ("/audit-log", audit, "Centre"),
    ("/branches", branches, "Branches"),
    ("/rooms", rooms, "Branches"),
    ("/courses", courses, "Courses"),
    ("/staff", staff, "Staff"),
    ("/colleagues", colleagues, "Staff"),
    ("/salary-rules", salary_rules, "Staff"),
    ("/staff-attendance", staff_attendance, "Staff"),
    ("/students", students, "Students"),
    ("/groups", groups, "Groups"),
    ("/group-times", group_times, "Groups"),
    ("/timetable", timetable, "Groups"),
    ("/waitlist", waitlist_entries, "Groups"),
    ("/enrollments", enrollments, "Enrollments"),
    ("/discounts", discounts, "Enrollments"),
    ("/discount-rules", discount_rules, "Enrollments"),
    ("/contracts", contracts, "Documents"),
    ("/branches", links, "Door"),
    ("", cards, "Door"),
    ("/contract-template", contract_template, "Documents"),
    ("/lessons", lessons, "Lessons"),
    ("/holidays", holidays, "Lessons"),
    ("/lessons", lesson_study, "Study"),
    ("/exams", exams, "Study"),
    ("/materials", materials, "Study"),
    ("/students/{student_id}/instalments", instalments, "Students"),
    ("/students", progress, "Study"),
    ("/students", homes, "Homes"),
    ("/student-map", student_map, "Homes"),
    ("/certificates", certificates, "Study"),
    ("/groups", group_certificates, "Study"),
    ("/vacancies", vacancies, "Hiring"),
    ("/candidates", candidates, "Hiring"),
    ("/staff-documents", staff_documents, "Work"),
    ("/staff-leaves", staff_leaves, "Work"),
    ("/observations", observations, "Work"),
    ("/kpi", kpi, "Work"),
    ("/analytics", analytics, "Analytics"),
    ("/reports", reports, "Analytics"),
    ("/my-work", my_work, "Work"),
    ("/payments", payments, "Payments"),
    ("/ledger", ledger, "Payments"),
    ("/payment-providers", payment_providers, "Payments"),
    ("/online-payments", online_payments, "Payments"),
    ("/cash-shifts", cash_shifts, "Finance"),
    ("/cash-entries", cash_entries, "Finance"),
    ("/expense-templates", expense_templates, "Finance"),
    ("/payrolls", payrolls, "Finance"),
    ("/my-pay", my_pay, "Finance"),
    ("/finance", finance, "Finance"),
    ("/leads", leads, "Leads"),
    ("/lead-stages", lead_stages, "Leads"),
    ("/lead-tasks", lead_tasks, "Leads"),
    ("/campaigns", campaigns, "Leads"),
    ("/calls", calls, "Calls"),
    ("/phone-line", phone_line, "Calls"),
    ("", coins, "Coins"),
    ("/prizes", prizes, "Coins"),
    ("/prize-orders", orders, "Coins"),
    ("/assistant", assistant, "Assistant"),
    ("/chats", chats, "Chat"),
    ("/api-keys", api_keys, "Programs"),
    ("/webhooks", centre_webhooks, "Programs"),
    ("/messages", messages, "Messages"),
    ("/message-rules", message_rules, "Messages"),
    ("/push-devices", push_devices, "Messages"),
    ("/imports", imports, "Imports"),
):
    api_router.include_router(router, prefix=path, tags=[tag])
