import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field

from apps.schemas import Input, Output, Reference
from apps.types import AgreedAs


class PlaceInput(Input):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    has_agreed: Literal[True]  # nothing is stored without it


class HomeInput(PlaceInput):
    guardian_id: uuid.UUID | None = None  # who has agreed; empty: the student


class HomeRead(Output):
    """Without a point for those who may not see it, and after it has been erased."""

    latitude: float | None
    longitude: float | None
    agreed_by: str
    agreed_as: AgreedAs
    agreed_at: datetime
    created_by: Reference | None  # empty: sent from Telegram
    withdrawn_at: datetime | None


class StudentHomeRead(Output):
    home: HomeRead | None
    needs_parent: bool  # the student is a child: only a parent can agree


# --- the family -----------------------------------------------------------


class FamilyHome(Output):
    latitude: float | None
    longitude: float | None
    agreed_by: str | None
    agreed_at: datetime | None
    can_agree: bool  # a child cannot
    branch: "MapBranch"


# --- the map --------------------------------------------------------------


class MapBranch(Output):
    id: uuid.UUID
    name: str
    latitude: float | None
    longitude: float | None


class MapStudent(Output):
    id: uuid.UUID
    name: str
    latitude: float
    longitude: float
    branch: Reference
    distance_km: float | None  # in a straight line, to the own branch
    closer: Reference | None  # another branch that is nearer to their home


class MapArea(Output):
    """A square of about two kilometres, for those who may not see the homes."""

    latitude: float
    longitude: float
    students: int


class MapDistance(Output):
    up_to_km: int | None  # empty: farther than all of these
    students: int


class StudentMap(Output):
    students_total: int  # with a home or without
    located: int
    average_km: float | None
    closer_elsewhere: int
    distances: list[MapDistance]
    branches: list[MapBranch]
    is_exact: bool
    students: list[MapStudent]
    areas: list[MapArea]
    alone: int  # in squares with too few students to show them


FamilyHome.model_rebuild()
