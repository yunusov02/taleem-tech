import uuid

from sqlalchemy import or_
from sqlalchemy.orm import joinedload
from sqlmodel import select, update

from apps.auth.permissions import Permission
from apps.auth.tenancy import Tenant
from apps.branch.models import Branch
from apps.centre.service import check_custom_values
from apps.crud import apply, save, soft_delete
from apps.enrollment.discounts import give_siblings
from apps.enrollment.models import Enrollment
from apps.errors import ApiError, ErrorCode, not_found
from apps.group.service import TAKES_PLACE
from apps.homes.service import forget
from apps.payments.billing import get_balance
from apps.payments.referral import get_given, settle_referral
from apps.schemas import Reference
from apps.student.models import Guardian, Student, StudentGuardian
from apps.student.schemas import (
    GuardianInput,
    GuardianRead,
    GuardianUpdate,
    StudentDetail,
    StudentInput,
    StudentUpdate,
)
from apps.types import CustomFieldEntity


async def create_student(
    tenant: Tenant, data: StudentInput, *, commit: bool = True
) -> Student:
    await tenant.check((Branch, data.branch_id), (Student, data.referred_by_id))
    student = Student(**data.model_dump(exclude={"guardians"}))
    student.custom_values = await check_custom_values(
        tenant.session, CustomFieldEntity.STUDENT, data.custom_values
    )
    await save(tenant.session, student, commit=False)
    for guardian in data.guardians:
        await _link_guardian(tenant, student.id, guardian)
    await save(tenant.session, commit=commit)
    return student


async def update_student(tenant: Tenant, student: Student, data: StudentUpdate) -> None:
    await tenant.check((Branch, data.branch_id))
    values = data.model_dump(include={"referred_by_id"}, exclude_unset=True)
    is_brought = values.get("referred_by_id", student.referred_by_id)
    is_changed = is_brought != student.referred_by_id
    if is_changed:
        await _check_friend(tenant, student, is_brought)
    apply(student, data)
    if data.custom_values is not None:
        student.custom_values = await check_custom_values(
            tenant.session, CustomFieldEntity.STUDENT, data.custom_values
        )
    await save(tenant.session, student, commit=False)
    if is_changed:
        await settle_referral(tenant.session, student)  # perhaps it was forgotten
    await save(tenant.session)


async def _check_friend(
    tenant: Tenant, student: Student, friend_id: uuid.UUID | None
) -> None:
    if friend_id == student.id:
        raise ApiError(ErrorCode.REFERRAL_SELF)
    await tenant.check((Student, friend_id))
    if await get_given(tenant.session, student.id):
        raise ApiError(ErrorCode.REFERRAL_PAID)


async def _add_friends(tenant: Tenant, student: Student, detail: StudentDetail) -> None:
    friends = select(Student).where(
        or_(Student.id == student.referred_by_id, Student.referred_by_id == student.id)
    )
    for friend in await tenant.session.exec(friends.order_by(Student.created_at)):
        name = Reference(id=friend.id, name=friend.name)
        if friend.id == student.referred_by_id:
            detail.referred_by = name
        else:
            detail.has_brought.append(name)


async def delete_student(tenant: Tenant, student: Student) -> None:
    current = select(Enrollment.id).where(
        Enrollment.student_id == student.id, Enrollment.status.in_(TAKES_PLACE)
    )
    if (await tenant.session.exec(current.limit(1))).first():
        raise ApiError(ErrorCode.STUDENT_IN_GROUP)
    if await get_balance(tenant.session, student.id):
        raise ApiError(ErrorCode.BALANCE_NOT_ZERO)
    await forget(tenant.session, student.id)  # where they live
    await soft_delete(tenant.session, student)


async def get_detail(tenant: Tenant, student_id: uuid.UUID) -> StudentDetail:
    student = await tenant.get(
        Student, student_id, joinedload(Student.branch), fresh=True
    )
    detail = StudentDetail.model_validate(student)
    if tenant.can(Permission.PAYMENTS_READ):
        detail.balance = await get_balance(tenant.session, student.id)
    detail.guardians = await get_guardians(tenant, student.id)
    if tenant.can(Permission.STUDENTS_MANAGE):
        await _add_friends(tenant, student, detail)
    return detail


# --- guardians ------------------------------------------------------------


async def get_guardians(tenant: Tenant, student_id: uuid.UUID) -> list[GuardianRead]:
    links = await tenant.session.exec(
        select(StudentGuardian)
        .join(Guardian, Guardian.id == StudentGuardian.guardian_id)
        .where(StudentGuardian.student_id == student_id)
        .options(joinedload(StudentGuardian.guardian))
        .order_by(StudentGuardian.is_primary.desc(), Guardian.full_name)
    )
    return [
        GuardianRead(
            id=link.guardian.id,
            full_name=link.guardian.full_name,
            phone_number=link.guardian.phone_number,
            relation=link.relation,
            is_primary=link.is_primary,
        )
        for link in links
    ]


async def _demote_primary(tenant: Tenant, student_id: uuid.UUID) -> None:
    """Before another guardian becomes the main contact."""
    await tenant.session.exec(
        update(StudentGuardian)
        .where(StudentGuardian.student_id == student_id)
        .values(is_primary=False)
    )


async def _link_guardian(
    tenant: Tenant, student_id: uuid.UUID, data: GuardianInput
) -> None:
    session = tenant.session
    known = select(Guardian).where(Guardian.phone_number == data.phone_number)
    guardian = (await session.exec(known)).first()
    if guardian is None:
        guardian = Guardian(full_name=data.full_name, phone_number=data.phone_number)
        await save(session, guardian, commit=False)
    elif await session.get(StudentGuardian, (student_id, guardian.id)):
        raise ApiError(ErrorCode.GUARDIAN_ADDED)

    if data.is_primary:
        await _demote_primary(tenant, student_id)
    link = StudentGuardian(
        student_id=student_id,
        guardian_id=guardian.id,
        relation=data.relation,
        is_primary=data.is_primary,
    )
    await save(session, link, commit=False)


async def _get_link(
    tenant: Tenant, student_id: uuid.UUID, guardian_id: uuid.UUID
) -> StudentGuardian:
    link = await tenant.session.get(StudentGuardian, (student_id, guardian_id))
    if link is None:
        raise not_found("Guardian")
    return link


async def add_guardian(tenant: Tenant, student: Student, data: GuardianInput) -> None:
    await _link_guardian(tenant, student.id, data)
    await save(tenant.session)
    await give_siblings(tenant.session)


async def update_guardian(
    tenant: Tenant, student: Student, guardian_id: uuid.UUID, data: GuardianUpdate
) -> None:
    """The name and the phone number change for all children of this person."""
    link = await _get_link(tenant, student.id, guardian_id)
    guardian = await tenant.session.get_one(Guardian, guardian_id)
    if data.is_primary:
        await _demote_primary(tenant, student.id)
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(link if key in ("relation", "is_primary") else guardian, key, value)
    await save(tenant.session, link, guardian)


async def remove_guardian(
    tenant: Tenant, student: Student, guardian_id: uuid.UUID
) -> None:
    """Only the link: the guardian may have other children here."""
    link = await _get_link(tenant, student.id, guardian_id)
    await tenant.session.delete(link)
    await save(tenant.session)
    await give_siblings(tenant.session)
