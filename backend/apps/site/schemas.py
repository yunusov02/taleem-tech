import re
import uuid
from typing import Annotated, Any, Self

from pydantic import BeforeValidator, Field, model_validator

from apps.documents.words import Language
from apps.schemas import Input, Output
from apps.types import SiteBlockKind, SiteColour

MOST_ITEMS = 12


def _name_of(*hosts: str) -> BeforeValidator:
    """`https://t.me/markaz`, `@markaz` and `markaz` are the same."""
    start = "|".join(re.escape(host) for host in hosts)
    pattern = re.compile(rf"^(https?://)?(www\.)?({start})/", re.IGNORECASE)

    def shorten(value: Any) -> Any:
        if not isinstance(value, str):
            return value
        name = pattern.sub("", value.strip()).split("?")[0]
        return name.strip("/@") or None

    return BeforeValidator(shorten)


Telegram = Annotated[
    str | None,
    Field(default=None, pattern=r"^\w{5,32}$"),
    _name_of("t.me", "telegram.me"),
]
Instagram = Annotated[
    str | None, Field(default=None, pattern=r"^[\w.]{1,30}$"), _name_of("instagram.com")
]
Youtube = Annotated[
    str | None, Field(default=None, pattern=r"^[\w.-]{3,30}$"), _name_of("youtube.com")
]


class Item(Input):
    """A teacher, a result, a review, a photo or a question with its answer."""

    title: str = Field(default="", max_length=150)
    text: str = Field(default="", max_length=800)
    picture_id: uuid.UUID | None = None


class Block(Input):
    kind: SiteBlockKind
    is_shown: bool = True
    title: str = Field(default="", max_length=80)  # empty: the usual one
    text: str = Field(default="", max_length=2000)
    items: list[Item] = Field(default=[], max_length=MOST_ITEMS)


class SiteInput(Input):
    slug: str = Field(pattern=r"^[a-z][a-z0-9-]{2,39}$")
    is_published: bool
    language: Language
    colour: SiteColour
    headline: str = Field(min_length=3, max_length=120)
    intro: str = Field(default="", max_length=600)
    cover_id: uuid.UUID | None = None
    shows_prices: bool = True
    telegram: Telegram
    instagram: Instagram
    youtube: Youtube
    blocks: list[Block]

    @model_validator(mode="after")
    def _each_block_once(self) -> Self:
        if sorted(b.kind for b in self.blocks) != sorted(SiteBlockKind):
            raise ValueError("`blocks` has every kind of block, and each of them once")
        return self


class SiteRead(Output):
    slug: str
    is_published: bool
    language: Language
    colour: SiteColour
    headline: str
    intro: str
    cover_id: uuid.UUID | None
    shows_prices: bool
    telegram: str | None
    instagram: str | None
    youtube: str | None
    blocks: list[Block]
    link: str


class PictureRead(Output):
    id: uuid.UUID  # it is shown at /api/v1/site-pictures/{id}
