import uuid
from datetime import datetime

from pydantic import Field, computed_field

from apps.schemas import Input, Output, Reference, partial
from apps.settings import settings
from apps.types import CandidateStage, PhoneNumber


class VacancyInput(Input):
    title: str = Field(min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=5000)
    pay: str | None = Field(default=None, max_length=100)
    branch_id: uuid.UUID | None = None
    is_open: bool = True


VacancyUpdate = partial("VacancyUpdate", VacancyInput)


class VacancyRead(Output):
    id: uuid.UUID
    title: str
    description: str | None
    pay: str | None
    branch: Reference | None
    is_open: bool
    code: str = Field(exclude=True)
    candidates: int
    new: int  # nobody has spoken with them yet
    created_at: datetime

    @computed_field
    @property
    def link(self) -> str:
        return f"{settings.PUBLIC_URL}/v/{self.code}"


class CandidateInput(Input):
    name: str = Field(min_length=2, max_length=150)
    phone_number: PhoneNumber
    vacancy_id: uuid.UUID | None = None
    about: str | None = Field(default=None, max_length=5000)
    notes: str | None = Field(default=None, max_length=5000)
    stage: CandidateStage = CandidateStage.NEW
    meeting_at: datetime | None = None


class _CandidateChanges(CandidateInput):
    staff_id: uuid.UUID | None = None


CandidateUpdate = partial("CandidateUpdate", _CandidateChanges)


class VacancyTitle(Output):
    id: uuid.UUID
    title: str


class CandidateRead(Output):
    id: uuid.UUID
    name: str
    phone_number: str
    about: str | None
    notes: str | None
    stage: CandidateStage
    meeting_at: datetime | None
    vacancy: VacancyTitle | None
    staff_id: uuid.UUID | None
    created_at: datetime


class VacancyForm(Output):
    """What a stranger may know."""

    centre: str
    phone: str | None
    title: str
    description: str | None
    pay: str | None
    branch: str | None


class VacancyApplication(Input):
    name: str = Field(min_length=2, max_length=150)
    phone_number: PhoneNumber
    about: str | None = Field(default=None, max_length=2000)
    website: str = ""  # a person does not see it, a robot fills it in
