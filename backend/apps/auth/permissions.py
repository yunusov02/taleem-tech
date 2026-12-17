"""What can be allowed, and the roles a new centre starts with.

The list of permissions is code, because each one is checked by some endpoint. Which
role has which permission is data: a centre changes it in the `role` table.
"""

from dataclasses import dataclass
from enum import Enum

from apps.types import RoleCode


class Permission(str, Enum):
    SETTINGS_MANAGE = "settings.manage"  # the centre, its rules and custom fields
    ROLES_MANAGE = "roles.manage"
    AUDIT_READ = "audit.read"

    BRANCHES_MANAGE = "branches.manage"
    ROOMS_MANAGE = "rooms.manage"
    COURSES_MANAGE = "courses.manage"

    STAFF_READ = "staff.read"
    STAFF_MANAGE = "staff.manage"  # working hours and attendance
    ACCOUNTS_MANAGE = "accounts.manage"  # logins, roles, branches of staff

    STUDENTS_READ = "students.read"
    STUDENTS_MANAGE = "students.manage"
    LOCATIONS_READ = "locations.read"  # where exactly a student lives
    GROUPS_READ = "groups.read"  # with the schedule and lessons
    GROUPS_MANAGE = "groups.manage"
    ATTENDANCE_MARK = "attendance.mark"

    PAYMENTS_READ = "payments.read"  # and balances
    PAYMENTS_CREATE = "payments.create"  # and own cash shifts
    PAYMENTS_CANCEL = "payments.cancel"  # and refunds
    PRICES_MANAGE = "prices.manage"  # agreed prices, discounts, corrections

    FINANCE_READ = "finance.read"
    FINANCE_MANAGE = "finance.manage"
    PAYROLL_READ = "payroll.read"
    PAYROLL_MANAGE = "payroll.manage"

    LEADS_READ = "leads.read"
    LEADS_MANAGE = "leads.manage"
    SITE_MANAGE = "site.manage"  # the public page of the centre

    CALLS_READ = "calls.read"  # who has called, and to call from here
    CALLS_LISTEN = "calls.listen"  # recordings

    # Asks the AI about what the other permissions let this person see.
    ASSISTANT_USE = "assistant.use"


# Whoever has these can give themselves everything else. They can be handed out only
# by somebody who has them too.
SENSITIVE = {
    Permission.SETTINGS_MANAGE,
    Permission.ROLES_MANAGE,
    Permission.ACCOUNTS_MANAGE,
}


@dataclass(frozen=True)
class DefaultRole:
    name: str
    permissions: frozenset[Permission]
    own_groups_only: bool = False


P = Permission

_OFFICE = {
    P.STUDENTS_READ,
    P.STUDENTS_MANAGE,
    P.GROUPS_READ,
    P.GROUPS_MANAGE,
    P.ATTENDANCE_MARK,
    P.PAYMENTS_READ,
    P.PAYMENTS_CREATE,
    P.LEADS_READ,
    P.LEADS_MANAGE,
    P.CALLS_READ,
}
_MONEY = {
    P.PAYMENTS_READ,
    P.PAYMENTS_CREATE,
    P.PAYMENTS_CANCEL,
    P.PRICES_MANAGE,
    P.FINANCE_READ,
    P.FINANCE_MANAGE,
}

DEFAULT_ROLES: dict[RoleCode, DefaultRole] = {
    RoleCode.CEO: DefaultRole("Direktor", frozenset(Permission)),
    RoleCode.MANAGER: DefaultRole(
        "Menejer",
        frozenset(
            _OFFICE
            | _MONEY
            | {
                P.LOCATIONS_READ,
                P.SITE_MANAGE,
                P.CALLS_LISTEN,
                P.ASSISTANT_USE,
                P.ROOMS_MANAGE,
                P.COURSES_MANAGE,
                P.STAFF_READ,
                P.STAFF_MANAGE,
            }
        ),
    ),
    RoleCode.ADMIN: DefaultRole("Administrator", frozenset(_OFFICE)),
    RoleCode.TEACHER: DefaultRole(
        "O'qituvchi",
        frozenset({P.STUDENTS_READ, P.GROUPS_READ, P.ATTENDANCE_MARK}),
        own_groups_only=True,
    ),
    RoleCode.FINANCE: DefaultRole(
        "Moliyachi",
        frozenset(
            _MONEY
            | {
                P.STUDENTS_READ,
                P.STAFF_READ,
                P.PAYROLL_READ,
                P.PAYROLL_MANAGE,
                P.ASSISTANT_USE,
            }
        ),
    ),
    RoleCode.HR: DefaultRole(
        "HR",
        frozenset(
            {
                P.STAFF_READ,
                P.STAFF_MANAGE,
                P.ACCOUNTS_MANAGE,
                P.PAYROLL_READ,
                P.GROUPS_READ,  # to sit in lessons
            }
        ),
    ),
    RoleCode.MARKETING: DefaultRole(
        "Marketing",
        frozenset(
            {
                P.LEADS_READ,
                P.LEADS_MANAGE,
                P.SITE_MANAGE,
                P.CALLS_READ,
                P.ASSISTANT_USE,
            }
        ),
    ),
    RoleCode.TECH_STAFF: DefaultRole("Texnik xodim", frozenset()),
}
