import uuid
from typing import Any

from sqlalchemy import CheckConstraint, Index, LargeBinary
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from apps.db.basemodel import CentreOwned, SoftDelete, Table, choice
from apps.settings import settings
from apps.types import SiteColour


class Site(Table, CentreOwned, SoftDelete, table=True):
    """The public page of a centre. One for each."""

    __table_args__ = (
        Index("uq_site_centre", "centre_id", unique=True),
        Index("uq_site_slug", "slug", unique=True),  # among all centres
        CheckConstraint("slug ~ '^[a-z][a-z0-9-]{2,39}$'", name="slug"),
        CheckConstraint("language IN ('uz', 'ru')", name="language"),
    )

    slug: str = Field(max_length=40, nullable=False)  # tizm.qtest.uz/c/<slug>
    is_published: bool = Field(default=False, nullable=False)
    # Of the words that the centre does not write itself: "Phone", "Send".
    language: str = Field(default="uz", max_length=2, nullable=False)
    colour: SiteColour = Field(
        default=SiteColour.BLUE, sa_type=choice(SiteColour), nullable=False
    )
    headline: str = Field(max_length=120, nullable=False)
    intro: str = Field(default="", max_length=600, nullable=False)
    cover_id: uuid.UUID | None = Field(default=None)  # a row of site_picture
    shows_prices: bool = Field(default=True, nullable=False)
    # Names, not links: a link could lead anywhere.
    telegram: str | None = Field(default=None, max_length=32)
    instagram: str | None = Field(default=None, max_length=30)
    youtube: str | None = Field(default=None, max_length=30)
    # In the order of the page: apps/site/schemas.py, Block.
    blocks: list[dict[str, Any]] = Field(sa_type=JSONB, nullable=False)

    @property
    def link(self) -> str:
        return f"{settings.PUBLIC_URL}/c/{self.slug}"


class SitePicture(Table, CentreOwned, table=True):
    __tablename__ = "site_picture"

    media_type: str = Field(max_length=20, nullable=False)
    content: bytes = Field(sa_type=LargeBinary, nullable=False)
