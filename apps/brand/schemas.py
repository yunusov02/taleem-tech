import re
from datetime import datetime
from typing import Annotated, Literal
from urllib.parse import urlsplit

import idna
from pydantic import AfterValidator, Field

from apps.schemas import Input, Output
from apps.settings import settings
from apps.types import DomainProblem, DomainState, SiteColour

_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_NAME = re.compile(rf"(?:{_LABEL}\.)+(?:[a-z]{{2,63}}|xn--[a-z0-9-]{{1,58}}[a-z0-9])")


def _ours() -> set[str]:
    return {urlsplit(settings.PUBLIC_URL).hostname or "", *settings.ALLOWED_HOSTS}


def _plain(value: str) -> str:
    """People paste the whole address: https://Ustoz.uz/login → ustoz.uz"""
    name = re.sub(r"^https?://", "", value.strip().lower())
    name = re.split(r"[/?#]", name, maxsplit=1)[0].rstrip(".")
    try:
        name = idna.encode(name, uts46=True).decode()
    except idna.IDNAError as error:
        raise ValueError("This is not a name of a site") from error
    if len(name) > 230 or not _NAME.fullmatch(name):
        raise ValueError("This is not a name of a site")
    if any(name == own or own.endswith(f".{name}") for own in _ours()):
        raise ValueError("This name is ours")
    return name


class DomainInput(Input):
    name: Annotated[str, Field(min_length=4, max_length=300), AfterValidator(_plain)]


class DomainRecord(Output):
    """What has to be written where the name was bought."""

    kind: Literal["TXT", "A", "AAAA"]
    host: str
    value: str


class DomainRead(Output):
    name: str
    state: DomainState
    problem: DomainProblem | None
    checked_at: datetime | None
    records: list[DomainRecord]  # only the proof, if our own address is not known now


class Brand(Output):
    """Whose address this is."""

    name: str
    logo_url: str | None
    colour: SiteColour
    has_site: bool
