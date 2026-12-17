import uuid
from datetime import datetime

from sqlalchemy import Index, text
from sqlmodel import Field

from apps.auth.models import Membership
from apps.branch.models import Branch
from apps.db.basemodel import (
    TIMESTAMP,
    CentreOwned,
    SoftDelete,
    Table,
    choice,
    reference,
    related,
)
from apps.types import CandidateStage


class Vacancy(Table, CentreOwned, SoftDelete, table=True):
    """Whom the centre is looking for. Its link can be published anywhere."""

    title: str = Field(max_length=150, nullable=False)
    description: str | None = Field(default=None)
    pay: str | None = Field(default=None, max_length=100)  # in words: "4–6 mln so'm"
    # Empty: for any branch.
    branch_id: uuid.UUID | None = reference("branch.id", optional=True)
    is_open: bool = Field(default=True, nullable=False)
    # The address of the form: unique in the whole system, it says which centre it is.
    code: str = Field(max_length=20, nullable=False, unique=True)
    created_by_id: uuid.UUID | None = reference("membership.id", optional=True)

    branch: Branch | None = related()


class Candidate(Table, CentreOwned, SoftDelete, table=True):
    """Somebody who wants to work here."""

    __table_args__ = (
        Index(
            "uq_candidate_phone",
            "centre_id",
            "phone_number",
            "vacancy_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("ix_candidate_list", "centre_id", "created_at"),
    )

    vacancy_id: uuid.UUID | None = reference("vacancy.id", optional=True)
    name: str = Field(max_length=150, nullable=False)
    phone_number: str = Field(max_length=20, nullable=False)
    about: str | None = Field(default=None)  # in their own words
    notes: str | None = Field(default=None)  # of the office
    stage: CandidateStage = Field(
        default=CandidateStage.NEW, sa_type=choice(CandidateStage), nullable=False
    )
    meeting_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)
    # Who they have become here.
    staff_id: uuid.UUID | None = reference("membership.id", optional=True)
    # Empty: they have filled in the form themselves.
    created_by_id: uuid.UUID | None = reference("membership.id", optional=True)

    vacancy: Vacancy | None = related()
    staff: Membership | None = related(foreign_keys="Candidate.staff_id")
