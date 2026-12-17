from typing import Any

from sqlalchemy.orm import joinedload
from sqlmodel import func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps.auth.models import Membership
from apps.auth.tenancy import Tenant
from apps.branch.models import Branch
from apps.centre.models import Centre
from apps.crud import apply, one_at_a_time, save
from apps.errors import ApiError, ErrorCode
from apps.hiring.models import Candidate, Vacancy
from apps.hiring.schemas import CandidateInput, VacancyApplication, VacancyInput
from apps.marketing.campaigns import new_code
from apps.types import CandidateStage

WITH_VACANCY = (joinedload(Candidate.vacancy),)
LONGEST_ABOUT = 5000


def with_numbers(tenant: Tenant) -> Any:
    came = (
        select(func.count())
        .select_from(Candidate)
        .where(Candidate.vacancy_id == Vacancy.id, Candidate.deleted_at.is_(None))
        .correlate(Vacancy)
    )
    new = came.where(Candidate.stage == CandidateStage.NEW)
    return tenant.select(
        Vacancy,
        came.scalar_subquery().label("candidates"),
        new.scalar_subquery().label("new"),
    ).options(joinedload(Vacancy.branch))


def describe(tenant: Tenant, row: Any) -> dict[str, Any]:
    vacancy, candidates, new = row
    return {
        **vacancy.model_dump(),
        "branch": vacancy.branch,
        "candidates": candidates,
        "new": new,
        "link": f"{tenant.centre.public_url}/v/{vacancy.code}",
    }


async def create_vacancy(tenant: Tenant, data: VacancyInput) -> Vacancy:
    await tenant.check((Branch, data.branch_id))
    _check_place(tenant, data.branch_id)
    vacancy = Vacancy(**data.model_dump(), code=new_code(), created_by_id=tenant.id)
    await save(tenant.session, vacancy)
    return vacancy


def _check_place(tenant: Tenant, branch_id: Any) -> None:
    """Only somebody who works in every branch looks for people for all of them."""
    if branch_id is None and tenant.branch_ids is not None:
        raise ApiError(ErrorCode.NO_BRANCH_CHOSEN)


async def update_vacancy(tenant: Tenant, vacancy: Vacancy, data: VacancyInput) -> None:
    if "branch_id" in data.model_fields_set:
        await tenant.check((Branch, data.branch_id))
        _check_place(tenant, data.branch_id)
    apply(vacancy, data)
    await save(tenant.session, vacancy)


async def create_candidate(tenant: Tenant, data: CandidateInput) -> Candidate:
    await tenant.check((Vacancy, data.vacancy_id))
    candidate = Candidate(**data.model_dump(), created_by_id=tenant.id)
    await save(tenant.session, candidate)
    return candidate


async def update_candidate(tenant: Tenant, candidate: Candidate, data: Any) -> None:
    await tenant.check((Vacancy, data.vacancy_id), (Membership, data.staff_id))
    apply(candidate, data)
    if candidate.staff_id is not None:
        candidate.stage = CandidateStage.HIRED
    await save(tenant.session, candidate)


# --- the public form ------------------------------------------------------


async def find_open(session: AsyncSession, code: str) -> tuple[Vacancy, Centre] | None:
    """The session is not bound to a centre: the code says which one it is."""
    statement = (
        select(Vacancy, Centre)
        .join(Centre, Centre.id == Vacancy.centre_id)
        .where(Vacancy.code == code, Vacancy.is_open, Centre.is_active)
        .options(joinedload(Vacancy.branch))
    )
    return (await session.exec(statement)).first()


async def receive(
    session: AsyncSession, vacancy: Vacancy, data: VacancyApplication
) -> None:
    """The session is bound to the centre. Writing again adds to what is known."""
    await one_at_a_time(session, f"candidate {data.phone_number}")
    statement = select(Candidate).where(
        Candidate.vacancy_id == vacancy.id, Candidate.phone_number == data.phone_number
    )
    known = (await session.exec(statement)).first()
    if known is None:
        person = data.model_dump(exclude={"website"})
        await save(session, Candidate(**person, vacancy_id=vacancy.id))
        return
    old = known.about or ""
    if data.about and data.about not in old and len(old) < LONGEST_ABOUT:
        known.about = "\n".join(filter(None, [old, data.about]))
        await save(session, known)
