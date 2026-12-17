import uuid
from typing import Annotated

from fastapi import APIRouter, status
from sqlalchemy.orm import joinedload, selectinload

from apps.auth.permissions import Permission
from apps.auth.tenancy import Tenant, TenantDependency, can, owned
from apps.crud import PageParameters, paginate, save
from apps.enrollment import discounts as rules
from apps.enrollment import service
from apps.enrollment.models import Discount, DiscountRule, Enrollment
from apps.enrollment.schemas import (
    DiscountInput,
    DiscountRuleInput,
    DiscountRuleRead,
    DiscountRuleUpdate,
    DiscountUpdate,
    EnrollmentInput,
    EnrollmentRead,
    EnrollmentUpdate,
    FreezeInput,
    LeaveInput,
    PromoCodeInput,
    TransferInput,
)
from apps.schemas import Page
from apps.types import EnrollmentStatus

enrollments = APIRouter()
discounts = APIRouter()
discount_rules = APIRouter(dependencies=[can(Permission.PRICES_MANAGE)])

READ = can(Permission.GROUPS_READ)
MANAGE = can(Permission.GROUPS_MANAGE)
PRICES = can(Permission.PRICES_MANAGE)

WITH_PEOPLE = (joinedload(Enrollment.student), joinedload(Enrollment.group))
WITH_DETAILS = (
    *WITH_PEOPLE,
    selectinload(Enrollment.discounts),
    selectinload(Enrollment.freezes),
)
OwnedEnrollment = Annotated[Enrollment, owned(Enrollment, "enrollment_id")]
OwnedDiscount = Annotated[Discount, owned(Discount, "discount_id")]
OwnedRule = Annotated[DiscountRule, owned(DiscountRule, "discount_rule_id")]


async def _detail(tenant: Tenant, enrollment_id: uuid.UUID) -> Enrollment:
    return await tenant.get(Enrollment, enrollment_id, *WITH_DETAILS, fresh=True)


@enrollments.get("", response_model=Page[EnrollmentRead], dependencies=[READ])
async def list_enrollments(
    tenant: TenantDependency,
    page: PageParameters,
    group_id: uuid.UUID | None = None,
    student_id: uuid.UUID | None = None,
    status: EnrollmentStatus | None = None,
):
    """The students of a group, or the groups of a student."""
    # In one query: the list is the page of every group.
    statement = tenant.select(Enrollment).options(
        *WITH_PEOPLE,
        joinedload(Enrollment.discounts),
        joinedload(Enrollment.freezes),
    )
    if group_id is not None:
        statement = statement.where(Enrollment.group_id == group_id)
    if student_id is not None:
        statement = statement.where(Enrollment.student_id == student_id)
    if status is not None:
        statement = statement.where(Enrollment.status == status)
    return await paginate(
        tenant.session, statement, page, Enrollment.created_at.desc(), Enrollment.id
    )


@enrollments.post(
    "",
    response_model=EnrollmentRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[MANAGE],
)
async def enroll(data: EnrollmentInput, tenant: TenantDependency):
    enrollment = await service.enroll(tenant, data)
    return await _detail(tenant, enrollment.id)


@enrollments.get("/{enrollment_id}", response_model=EnrollmentRead, dependencies=[READ])
async def get_enrollment(enrollment: OwnedEnrollment, tenant: TenantDependency):
    return await _detail(tenant, enrollment.id)


@enrollments.patch(
    "/{enrollment_id}", response_model=EnrollmentRead, dependencies=[MANAGE]
)
async def update_enrollment(
    enrollment: OwnedEnrollment, data: EnrollmentUpdate, tenant: TenantDependency
):
    """A new price applies to lessons that are marked from now on."""
    await service.update(tenant, enrollment, data)
    return await _detail(tenant, enrollment.id)


@enrollments.post(
    "/{enrollment_id}/freeze", response_model=EnrollmentRead, dependencies=[MANAGE]
)
async def freeze(
    enrollment: OwnedEnrollment, data: FreezeInput, tenant: TenantDependency
):
    """A break: the place is kept, nothing is charged."""
    await service.freeze(tenant, enrollment, data)
    return await _detail(tenant, enrollment.id)


@enrollments.post(
    "/{enrollment_id}/unfreeze", response_model=EnrollmentRead, dependencies=[MANAGE]
)
async def unfreeze(enrollment: OwnedEnrollment, tenant: TenantDependency):
    await service.unfreeze(tenant, enrollment)
    return await _detail(tenant, enrollment.id)


@enrollments.post(
    "/{enrollment_id}/leave", response_model=EnrollmentRead, dependencies=[MANAGE]
)
async def leave_group(
    enrollment: OwnedEnrollment, data: LeaveInput, tenant: TenantDependency
):
    await service.leave(tenant, enrollment, data)
    return await _detail(tenant, enrollment.id)


@enrollments.post(
    "/{enrollment_id}/transfer",
    response_model=EnrollmentRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[MANAGE],
)
async def transfer(
    enrollment: OwnedEnrollment, data: TransferInput, tenant: TenantDependency
):
    """To another group. The answer is the place in the new group."""
    moved = await service.transfer(tenant, enrollment, data)
    return await _detail(tenant, moved.id)


@enrollments.delete(
    "/{enrollment_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[MANAGE]
)
async def delete_enrollment(
    enrollment: OwnedEnrollment, tenant: TenantDependency
) -> None:
    await service.remove(tenant, enrollment)


@enrollments.post(
    "/{enrollment_id}/discounts",
    response_model=EnrollmentRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[PRICES],
)
async def add_discount(
    enrollment: OwnedEnrollment, data: DiscountInput, tenant: TenantDependency
):
    await service.add_discount(tenant, enrollment, data)
    return await _detail(tenant, enrollment.id)


@enrollments.post(
    "/{enrollment_id}/promo-code", response_model=EnrollmentRead, dependencies=[MANAGE]
)
async def use_promo_code(
    enrollment: OwnedEnrollment, data: PromoCodeInput, tenant: TenantDependency
):
    """The director has allowed it beforehand, so no right to prices is needed."""
    await rules.use_code(tenant, enrollment, data.code)
    await save(tenant.session)
    return await _detail(tenant, enrollment.id)


@discounts.patch("/{discount_id}", response_model=EnrollmentRead, dependencies=[PRICES])
async def end_discount(
    discount: OwnedDiscount, data: DiscountUpdate, tenant: TenantDependency
):
    await service.end_discount(tenant, discount, data.valid_to)
    return await _detail(tenant, discount.enrollment_id)


@discounts.delete(
    "/{discount_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[PRICES]
)
async def delete_discount(discount: OwnedDiscount, tenant: TenantDependency) -> None:
    await service.delete_discount(tenant, discount)


# --- rules ----------------------------------------------------------------


@discount_rules.get("", response_model=list[DiscountRuleRead])
async def list_rules(tenant: TenantDependency):
    return await rules.get_rules(tenant)


@discount_rules.post(
    "", response_model=DiscountRuleRead, status_code=status.HTTP_201_CREATED
)
async def create_rule(data: DiscountRuleInput, tenant: TenantDependency):
    """The one for siblings is given at once to everybody who has a right to it."""
    rule = await rules.create_rule(tenant, data)
    return await rules.get_rule(tenant, rule.id)


@discount_rules.patch("/{discount_rule_id}", response_model=DiscountRuleRead)
async def update_rule(
    rule: OwnedRule, data: DiscountRuleUpdate, tenant: TenantDependency
):
    await rules.update_rule(tenant, rule, data)
    return await rules.get_rule(tenant, rule.id)


@discount_rules.delete("/{discount_rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_rule(rule: OwnedRule, tenant: TenantDependency) -> None:
    """Discounts that were given by a code or for a payment stay."""
    await rules.delete_rule(tenant, rule)
