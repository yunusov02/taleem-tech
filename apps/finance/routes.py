import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, status
from sqlalchemy.orm import joinedload

from apps import clock
from apps.auth.models import Membership
from apps.auth.permissions import Permission
from apps.auth.tenancy import EVERYBODY, Tenant, TenantDependency, can, owned
from apps.branch.models import Branch
from apps.crud import PageParameters, apply, matches, paginate, save, soft_delete
from apps.finance import details, payroll, service
from apps.finance.models import CashEntry, CashShift, ExpenseTemplate, Payroll
from apps.finance.schemas import (
    AdvanceInput,
    CashEntryInput,
    CashEntryRead,
    CloseShiftInput,
    CountInput,
    Done,
    ExpenseTemplateInput,
    ExpenseTemplateRead,
    ExpenseTemplateUpdate,
    MonthInput,
    OpenShiftInput,
    PayDetails,
    PayInput,
    PayMonthInput,
    PayrollInput,
    PayrollRead,
    PayrollUpdate,
    ReverseInput,
    ShiftRead,
)
from apps.schemas import Page
from apps.types import CashCategory, PaymentMethod, PayrollStatus
from apps.users.models import User

cash_shifts = APIRouter()
cash_entries = APIRouter()
expense_templates = APIRouter()
payrolls = APIRouter()
my_pay = APIRouter()

NO_CONTENT = status.HTTP_204_NO_CONTENT
CASHIER = can(Permission.PAYMENTS_CREATE)
READ = can(Permission.FINANCE_READ)
MANAGE = can(Permission.FINANCE_MANAGE)
PAYROLL_READ = can(Permission.PAYROLL_READ)
PAYROLL_MANAGE = can(Permission.PAYROLL_MANAGE)

WITH_CASHIER = joinedload(CashShift.cashier).joinedload(Membership.user)
OwnedShift = Annotated[CashShift, owned(CashShift, "shift_id")]
OwnedEntry = Annotated[CashEntry, owned(CashEntry, "entry_id")]
OwnedTemplate = Annotated[ExpenseTemplate, owned(ExpenseTemplate, "template_id")]
OwnedPayroll = Annotated[Payroll, owned(Payroll, "payroll_id", *payroll.WITH_LINES)]


# --- cash shifts ----------------------------------------------------------


async def _shift(tenant: Tenant, shift_id: uuid.UUID) -> CashShift:
    return await tenant.get(CashShift, shift_id, WITH_CASHIER, fresh=True)


@cash_shifts.get("", response_model=Page[ShiftRead], dependencies=[CASHIER])
async def list_shifts(
    tenant: TenantDependency,
    page: PageParameters,
    branch_id: uuid.UUID | None = None,
    is_open: bool | None = None,
):
    """A cashier sees their own shifts, finance sees all of them."""
    statement = tenant.select(CashShift).options(WITH_CASHIER)
    if not tenant.can(Permission.FINANCE_READ):
        statement = statement.where(CashShift.cashier_id == tenant.id)
    if branch_id is not None:
        statement = statement.where(CashShift.branch_id == branch_id)
    if is_open is not None:
        statement = statement.where(CashShift.closed_at.is_(None) == is_open)
    return await paginate(
        tenant.session, statement, page, CashShift.opened_at.desc(), CashShift.id
    )


@cash_shifts.post(
    "",
    response_model=ShiftRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[CASHIER],
)
async def open_shift(data: OpenShiftInput, tenant: TenantDependency):
    shift = await service.open_shift(tenant, data)
    return await _shift(tenant, shift.id)


@cash_shifts.post("/{shift_id}/close", response_model=ShiftRead, dependencies=[CASHIER])
async def close_shift(
    shift: OwnedShift, data: CloseShiftInput, tenant: TenantDependency
):
    """Compares the counted cash with what should be there."""
    await service.close_shift(tenant, shift.id, data)
    return await _shift(tenant, shift.id)


# --- cash book ------------------------------------------------------------


@cash_entries.get("", response_model=Page[CashEntryRead], dependencies=[READ])
async def list_cash_entries(
    tenant: TenantDependency,
    page: PageParameters,
    branch_id: uuid.UUID | None = None,
    category: CashCategory | None = None,
    method: PaymentMethod | None = None,
    day_from: date | None = None,
    day_to: date | None = None,
):
    """All money of the centre: payments, refunds, salaries, expenses."""
    statement = tenant.select(CashEntry).where(*matches(page.q, CashEntry.description))
    if branch_id is not None:
        statement = statement.where(CashEntry.branch_id == branch_id)
    if category is not None:
        statement = statement.where(CashEntry.category == category)
    if method is not None:
        statement = statement.where(CashEntry.method == method)
    if day_from is not None:
        statement = statement.where(CashEntry.occurred_at >= clock.at(day_from))
    if day_to is not None:
        end = clock.at(day_to + clock.DAY)
        statement = statement.where(CashEntry.occurred_at < end)
    return await paginate(
        tenant.session, statement, page, CashEntry.occurred_at.desc(), CashEntry.id
    )


@cash_entries.post(
    "",
    response_model=CashEntryRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[MANAGE],
)
async def create_cash_entry(data: CashEntryInput, tenant: TenantDependency):
    return await service.create_entry(tenant, data)


@cash_entries.post(
    "/{entry_id}/reverse",
    response_model=CashEntryRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[MANAGE],
)
async def reverse_cash_entry(
    entry: OwnedEntry, data: ReverseInput, tenant: TenantDependency
):
    """Entries are never deleted: this adds one with the opposite amount."""
    return await service.reverse_by_hand(tenant, entry, data.reason)


# --- expense templates ----------------------------------------------------


@expense_templates.get(
    "", response_model=Page[ExpenseTemplateRead], dependencies=[READ]
)
async def list_expense_templates(
    tenant: TenantDependency, page: PageParameters, branch_id: uuid.UUID | None = None
):
    statement = tenant.select(ExpenseTemplate).where(
        *matches(page.q, ExpenseTemplate.name)
    )
    if branch_id is not None:
        statement = statement.where(ExpenseTemplate.branch_id == branch_id)
    return await paginate(
        tenant.session, statement, page, ExpenseTemplate.name, ExpenseTemplate.id
    )


@expense_templates.post(
    "",
    response_model=ExpenseTemplateRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[MANAGE],
)
async def create_expense_template(data: ExpenseTemplateInput, tenant: TenantDependency):
    await tenant.check((Branch, data.branch_id))
    template = ExpenseTemplate(**data.model_dump())
    await save(tenant.session, template)
    return template


@expense_templates.patch(
    "/{template_id}", response_model=ExpenseTemplateRead, dependencies=[MANAGE]
)
async def update_expense_template(
    template: OwnedTemplate, data: ExpenseTemplateUpdate, tenant: TenantDependency
):
    apply(template, data)
    await save(tenant.session, template)
    return template


@expense_templates.delete(
    "/{template_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[MANAGE]
)
async def delete_expense_template(
    template: OwnedTemplate, tenant: TenantDependency
) -> None:
    await soft_delete(tenant.session, template)


# --- payroll --------------------------------------------------------------


async def _payroll(tenant: Tenant, payroll_id: uuid.UUID) -> Payroll:
    return await tenant.get(Payroll, payroll_id, *payroll.WITH_LINES, fresh=True)


@payrolls.get("", response_model=Page[PayrollRead], dependencies=[PAYROLL_READ])
async def list_payrolls(
    tenant: TenantDependency,
    page: PageParameters,
    staff_id: uuid.UUID | None = None,
    period: date | None = None,
    status: PayrollStatus | None = None,
):
    statement = (
        tenant.select(Payroll)
        .join(Membership, Membership.id == Payroll.membership_id)
        .join(User, User.id == Membership.user_id)
        .options(*payroll.WITH_LINES)
    )
    if staff_id is not None:
        statement = statement.where(Payroll.membership_id == staff_id)
    if period is not None:
        statement = statement.where(Payroll.period == clock.month_of(period))
    if status is not None:
        statement = statement.where(Payroll.status == status)
    return await paginate(
        tenant.session,
        statement,
        page,
        Payroll.period.desc(),
        User.first_name,
        User.last_name,
        Payroll.id,
    )


@payrolls.get(
    "/details/{staff_id}", response_model=PayDetails, dependencies=[PAYROLL_READ]
)
async def get_pay_details(
    member: Annotated[Membership, owned(Membership, "staff_id")],
    tenant: TenantDependency,
    period: date | None = None,
):
    """Lesson by lesson and student by student, as it is counted today."""
    month = clock.month_of(period or clock.today())
    return await details.get_details(tenant, member.id, month)


@payrolls.post("/count", status_code=NO_CONTENT, dependencies=[PAYROLL_MANAGE])
async def count_month(data: CountInput, tenant: TenantDependency) -> None:
    """Makes or refreshes the drafts. Approved ones stay as they are."""
    staff = [(Membership, staff_id) for staff_id in data.staff_ids or []]
    await tenant.check(*staff)
    await payroll.count_month(tenant, data.period, data.staff_ids)


@payrolls.post("/approve", response_model=Done, dependencies=[PAYROLL_MANAGE])
async def approve_month(data: MonthInput, tenant: TenantDependency):
    return {"count": await payroll.approve_month(tenant, data.period)}


@payrolls.post("/pay", response_model=Done, dependencies=[PAYROLL_MANAGE])
async def pay_month(data: PayMonthInput, tenant: TenantDependency):
    """Everybody whose pay is approved."""
    return {"count": await payroll.pay_month(tenant, data.period, data)}


@payrolls.post(
    "/advances",
    response_model=PayrollRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[PAYROLL_MANAGE],
)
async def give_advance(data: AdvanceInput, tenant: TenantDependency):
    written = await payroll.give_advance(tenant, data)
    return await _payroll(tenant, written.id)


@payrolls.post(
    "/{payroll_id}/advances/{line_id}/cancel",
    response_model=PayrollRead,
    dependencies=[PAYROLL_MANAGE],
)
async def cancel_advance(
    document: OwnedPayroll,
    line_id: uuid.UUID,
    data: ReverseInput,
    tenant: TenantDependency,
):
    """The money comes back to the cash book."""
    await payroll.cancel_advance(tenant, document.id, line_id, data.reason)
    return await _payroll(tenant, document.id)


@payrolls.get("/{payroll_id}", response_model=PayrollRead, dependencies=[PAYROLL_READ])
async def get_payroll(document: OwnedPayroll):
    return document


@payrolls.post(
    "",
    response_model=PayrollRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[PAYROLL_MANAGE],
)
async def create_payroll(data: PayrollInput, tenant: TenantDependency):
    written = await payroll.create_payroll(tenant, data)
    return await _payroll(tenant, written.id)


@payrolls.put(
    "/{payroll_id}", response_model=PayrollRead, dependencies=[PAYROLL_MANAGE]
)
async def replace_payroll_lines(
    document: OwnedPayroll, data: PayrollUpdate, tenant: TenantDependency
):
    """Only the lines written by hand: bonuses, penalties and the like."""
    await payroll.replace_lines(tenant, document.id, data.lines)
    return await _payroll(tenant, document.id)


@payrolls.post(
    "/{payroll_id}/approve", response_model=PayrollRead, dependencies=[PAYROLL_MANAGE]
)
async def approve_payroll(document: OwnedPayroll, tenant: TenantDependency):
    await payroll.approve(tenant, document.id)
    return await _payroll(tenant, document.id)


@payrolls.post(
    "/{payroll_id}/pay", response_model=PayrollRead, dependencies=[PAYROLL_MANAGE]
)
async def pay_payroll(document: OwnedPayroll, data: PayInput, tenant: TenantDependency):
    await payroll.pay(tenant, document.id, data)
    return await _payroll(tenant, document.id)


@payrolls.post(
    "/{payroll_id}/step-back",
    response_model=PayrollRead,
    dependencies=[PAYROLL_MANAGE],
)
async def step_back(
    document: OwnedPayroll, data: ReverseInput, tenant: TenantDependency
):
    """From paid to approved, from approved to a draft."""
    await payroll.step_back(tenant, document.id, data.reason)
    return await _payroll(tenant, document.id)


@payrolls.delete("/{payroll_id}", status_code=NO_CONTENT, dependencies=[PAYROLL_MANAGE])
async def delete_payroll(document: OwnedPayroll, tenant: TenantDependency) -> None:
    await payroll.delete_payroll(tenant, document.id)


@my_pay.get("", response_model=PayDetails, dependencies=[EVERYBODY])
async def get_my_pay(tenant: TenantDependency, period: date | None = None):
    """Everybody sees their own pay. Without a period: this month."""
    month = clock.month_of(period or clock.today())
    return await details.get_details(tenant, tenant.id, month)
