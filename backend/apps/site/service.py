"""The public page of a centre: what stands on it, and who may see it."""

import re
import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlmodel import delete, func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.auth.tenancy import Tenant
from apps.branch.models import Branch
from apps.brand.hosts import Own
from apps.centre.models import Centre
from apps.course.models import Course
from apps.crud import save
from apps.errors import ApiError, ErrorCode, not_found
from apps.pictures import check_picture
from apps.site.models import Site, SitePicture
from apps.site.schemas import Block, SiteInput
from apps.types import SiteBlockKind as Kind

MOST_PICTURES = 80
# A picture is sent before the page is saved with it.
UNUSED_FOR = timedelta(days=1)
# They are filled in from the start: the others would stand there empty.
READY = (Kind.COURSES, Kind.BRANCHES, Kind.FORM)


# Uzbek and Russian letters that are written with one Latin letter or two.
LATIN = str.maketrans(
    dict(
        zip(
            "абвгдезийклмнопрстуфхцыэўқғҳ",
            "abvgdeziyklmnoprstufxsieoqgh",
            strict=True,
        )
    )
    | {"ё": "yo", "ж": "j", "ч": "ch", "ш": "sh", "щ": "sh", "ю": "yu", "я": "ya"}
    | dict.fromkeys("ъь'`ʻʼ‘’")
)


def suggest_slug(name: str) -> str:
    """Oʻquv Markaz № 1 → oquv-markaz-1"""
    plain = re.sub(r"[^a-z0-9]+", "-", name.lower().translate(LATIN))
    plain = re.sub(r"^[^a-z]+", "", plain)[:40].strip("-")
    return plain if len(plain) >= 3 else f"markaz-{plain}".strip("-")


def new_site(centre: Centre) -> Site:
    """What the centre starts from. It is not stored until somebody saves it."""
    return Site(
        centre_id=centre.id,
        slug=suggest_slug(centre.name),
        headline=centre.name,
        intro=(centre.description or "")[:600],
        blocks=[
            Block(kind=kind, is_shown=kind in READY).model_dump(mode="json")
            for kind in Kind
        ],
    )


def link_of(site: Site, centre: Centre) -> str:
    """On its own address the page is the first thing that one sees."""
    return (
        f"{centre.public_url}/"
        if centre.domain
        else f"{centre.public_url}/c/{site.slug}"
    )


async def find_site(session: AsyncSession) -> Site | None:
    """Of the centre that the session is bound to."""
    return (await session.exec(select(Site))).first()


async def get_site(tenant: Tenant) -> Site:
    return await find_site(tenant.session) or new_site(tenant.centre)


def _pictures_of(data: SiteInput) -> set[uuid.UUID]:
    of_items = {item.picture_id for block in data.blocks for item in block.items}
    return {found for found in of_items | {data.cover_id} if found is not None}


async def _check_pictures(tenant: Tenant, data: SiteInput) -> set[uuid.UUID]:
    used = _pictures_of(data)
    known = select(func.count()).where(SitePicture.id.in_(used))
    if used and await tenant.session.scalar(known) != len(used):
        raise not_found("Picture")
    return used


def _columns(data: SiteInput) -> dict[str, Any]:
    """The blocks are stored as they were sent, the rest has its own types."""
    blocks = data.model_dump(mode="json")["blocks"]
    return {**data.model_dump(exclude={"blocks"}), "blocks": blocks}


async def check_page(tenant: Tenant, data: SiteInput) -> Site:
    """The same page, not stored: to look at it before it is saved."""
    await _check_pictures(tenant, data)
    return Site(centre_id=tenant.centre.id, **_columns(data))


async def save_site(tenant: Tenant, data: SiteInput) -> Site:
    used = await _check_pictures(tenant, data)
    site = await find_site(tenant.session)
    if site is None:
        site = Site(**_columns(data))
    else:
        for key, value in _columns(data).items():
            setattr(site, key, value)
    try:
        await save(tenant.session, site, commit=False)
    except ApiError as error:
        # The other centre is invisible from here, so only the database knows.
        if error.details.get("rule") == "uq_site_slug":
            raise ApiError(ErrorCode.SITE_ADDRESS_TAKEN) from error
        raise
    await tenant.session.exec(
        delete(SitePicture).where(
            SitePicture.id.not_in(used),
            SitePicture.created_at < clock.now() - UNUSED_FOR,
        )
    )
    await save(tenant.session)
    return site


async def add_picture(tenant: Tenant, content: bytes) -> SitePicture:
    media_type = check_picture(content)
    count = await tenant.session.scalar(select(func.count()).select_from(SitePicture))
    if count >= MOST_PICTURES:
        raise ApiError(ErrorCode.TOO_MANY_PICTURES)
    picture = SitePicture(content=content, media_type=media_type)
    await save(tenant.session, picture)
    return picture


async def find_picture(
    session: AsyncSession, picture_id: uuid.UUID
) -> SitePicture | None:
    """They are made to be seen, so the session is not bound to a centre."""
    statement = select(SitePicture).where(SitePicture.id == picture_id)
    return (await session.exec(statement)).first()


# --- the page -------------------------------------------------------------


@dataclass
class Content:
    """Everything that stands on the page."""

    centre: Centre
    site: Site
    courses: list[Course]
    branches: list[Branch]

    def shown(self) -> list[dict[str, Any]]:
        """Blocks with something in them."""
        own = {Kind.COURSES: self.courses, Kind.BRANCHES: self.branches}
        return [
            block
            for block in self.site.blocks
            if block["is_shown"]
            and (
                block["kind"] == Kind.FORM
                or own.get(Kind(block["kind"]))
                or block["text"]
                or block["items"]
            )
        ]


async def find_published(
    session: AsyncSession, slug: str | None = None, own: Own | None = None
) -> tuple[Site, Centre] | None:
    """The session is not bound to a centre: the address says which one it is.

    On the `own` address of a centre no other page is shown.
    """
    statement = (
        select(Site, Centre)
        .join(Centre, Centre.id == Site.centre_id)
        .where(
            *([Site.slug == slug] if slug is not None else []),
            *([Site.centre_id == own.centre_id] if own else []),
            Site.is_published,
            Centre.is_active,
            Centre.deleted_at.is_(None),
        )
    )
    return (await session.exec(statement)).first()


async def get_content(session: AsyncSession, centre: Centre, site: Site) -> Content:
    """The session is bound to the centre."""
    courses = select(Course).where(Course.is_active).order_by(Course.name)
    branches = select(Branch).order_by(Branch.created_at)
    return Content(
        centre=centre,
        site=site,
        courses=list((await session.exec(courses)).all()),
        branches=list((await session.exec(branches)).all()),
    )
