import uuid
from typing import Annotated

from fastapi import APIRouter, Path, Request, status

from apps.auth.permissions import Permission
from apps.auth.tenancy import TenantDependency, can, owned
from apps.crud import PageParameters, matches, paginate, soft_delete
from apps.db.session import Scope, SessionDependency, enter_centre
from apps.errors import ApiError, ErrorCode
from apps.hiring import service
from apps.hiring.models import Candidate, Vacancy
from apps.hiring.schemas import (
    CandidateInput,
    CandidateRead,
    CandidateUpdate,
    VacancyApplication,
    VacancyForm,
    VacancyInput,
    VacancyRead,
    VacancyUpdate,
)
from apps.marketing.applications import PER_HOUR, slow_down
from apps.schemas import Page
from apps.types import CandidateStage

vacancies = APIRouter(dependencies=[can(Permission.STAFF_MANAGE)])
candidates = APIRouter(dependencies=[can(Permission.STAFF_MANAGE)])
forms = APIRouter()  # without a token

OwnedVacancy = Annotated[Vacancy, owned(Vacancy, "vacancy_id")]
OwnedCandidate = Annotated[Candidate, owned(Candidate, "candidate_id")]
Code = Annotated[str, Path(max_length=20)]


# --- vacancies ------------------------------------------------------------


@vacancies.get("", response_model=list[VacancyRead])
async def list_vacancies(tenant: TenantDependency):
    statement = service.with_numbers(tenant).order_by(
        Vacancy.is_open.desc(), Vacancy.created_at.desc()
    )
    rows = (await tenant.session.exec(statement.limit(100))).all()
    return [service.describe(tenant, row) for row in rows]


async def _read(tenant: TenantDependency, vacancy: Vacancy):
    statement = service.with_numbers(tenant).where(Vacancy.id == vacancy.id)
    return service.describe(tenant, (await tenant.session.exec(statement)).one())


@vacancies.post("", response_model=VacancyRead, status_code=status.HTTP_201_CREATED)
async def create_vacancy(data: VacancyInput, tenant: TenantDependency):
    return await _read(tenant, await service.create_vacancy(tenant, data))


@vacancies.patch("/{vacancy_id}", response_model=VacancyRead)
async def update_vacancy(
    vacancy: OwnedVacancy, data: VacancyUpdate, tenant: TenantDependency
):
    await service.update_vacancy(tenant, vacancy, data)
    return await _read(tenant, vacancy)


@vacancies.delete("/{vacancy_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_vacancy(vacancy: OwnedVacancy, tenant: TenantDependency) -> None:
    """Its link stops working. The candidates stay."""
    await soft_delete(tenant.session, vacancy)


# --- candidates -----------------------------------------------------------


@candidates.get("", response_model=Page[CandidateRead])
async def list_candidates(
    tenant: TenantDependency,
    page: PageParameters,
    vacancy_id: uuid.UUID | None = None,
    stage: CandidateStage | None = None,
):
    statement = (
        tenant.select(Candidate)
        .where(*matches(page.q, Candidate.name, Candidate.phone_number))
        .options(*service.WITH_VACANCY)
    )
    if vacancy_id is not None:
        statement = statement.where(Candidate.vacancy_id == vacancy_id)
    if stage is not None:
        statement = statement.where(Candidate.stage == stage)
    return await paginate(
        tenant.session, statement, page, Candidate.created_at.desc(), Candidate.id
    )


@candidates.post("", response_model=CandidateRead, status_code=status.HTTP_201_CREATED)
async def create_candidate(data: CandidateInput, tenant: TenantDependency):
    candidate = await service.create_candidate(tenant, data)
    return await tenant.get(Candidate, candidate.id, *service.WITH_VACANCY, fresh=True)


@candidates.patch("/{candidate_id}", response_model=CandidateRead)
async def update_candidate(
    candidate: OwnedCandidate, data: CandidateUpdate, tenant: TenantDependency
):
    await service.update_candidate(tenant, candidate, data)
    return await tenant.get(Candidate, candidate.id, *service.WITH_VACANCY, fresh=True)


@candidates.delete("/{candidate_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_candidate(candidate: OwnedCandidate, tenant: TenantDependency) -> None:
    await soft_delete(tenant.session, candidate)


# --- the form that the link of a vacancy opens ----------------------------


async def _open(session: SessionDependency, code: str):
    found = await service.find_open(session, code)
    if found is None:
        raise ApiError(ErrorCode.LINK_CLOSED)
    return found


@forms.get("/{code}")
async def get_vacancy_form(code: Code, session: SessionDependency) -> VacancyForm:
    vacancy, centre = await _open(session, code)
    return VacancyForm(
        centre=centre.name,
        phone=centre.phone,
        title=vacancy.title,
        description=vacancy.description,
        pay=vacancy.pay,
        branch=vacancy.branch.name if vacancy.branch else None,
    )


@forms.post("/{code}", status_code=status.HTTP_204_NO_CONTENT)
async def apply_for_vacancy(
    code: Code, data: VacancyApplication, request: Request, session: SessionDependency
) -> None:
    vacancy, centre = await _open(session, code)
    await slow_down(request, code, PER_HOUR)
    if data.website:
        return  # a robot: let it think that it has succeeded
    await enter_centre(session, Scope(centre.id))
    await service.receive(session, vacancy, data)
