from datetime import datetime

from apps.schemas import Input, Output


class DoorLink(Output):
    link: str | None  # empty: there is no screen


class DoorRead(Output):
    centre: str
    branch: str
    logo_url: str | None
    # What the QR code says. Empty: there is no bot, only cards are read.
    code: str | None
    seconds: int  # until the next code


class CardInput(Input):
    code: str


class Welcome(Output):
    """Everybody at the entrance sees it, so there is only the first name."""

    name: str
    group: str | None  # empty: no lesson now
    starts_at: datetime | None
