from datetime import datetime

from sqlalchemy import Index, text
from sqlmodel import Field

from apps.db.basemodel import TIMESTAMP, CentreOwned, Table, choice
from apps.types import DomainProblem, DomainState


class CentreDomain(Table, CentreOwned, table=True):
    """The address that a centre wants to have. Links lead to it only while it works:
    then it is in `Centre.domain` as well."""

    __tablename__ = "centre_domain"
    __table_args__ = (
        Index("uq_centre_domain_centre", "centre_id", unique=True),
        # It belongs to whoever has proved it. Anybody may ask for it.
        Index(
            "uq_centre_domain_name",
            "name",
            unique=True,
            postgresql_where=text("state <> 'waiting_dns'"),
        ),
    )

    name: str = Field(max_length=253, nullable=False)
    proof: str = Field(max_length=64, nullable=False)  # it must stand in the DNS
    state: DomainState = Field(
        default=DomainState.WAITING_DNS, sa_type=choice(DomainState), nullable=False
    )
    problem: DomainProblem | None = Field(default=None, sa_type=choice(DomainProblem))
    checked_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)
