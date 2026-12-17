from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from sqlmodel import select

from apps.auth.permissions import Permission
from apps.auth.tenancy import TenantDependency, can
from apps.brand import icons, service
from apps.brand.hosts import own_of
from apps.brand.schemas import Brand, DomainInput, DomainRead
from apps.centre.logo import find_logo
from apps.centre.models import Centre
from apps.db.session import SessionDependency
from apps.errors import not_found
from apps.site.page import COLOURS
from apps.site.service import find_published

domain = APIRouter(dependencies=[can(Permission.SETTINGS_MANAGE)])
brand = APIRouter()
brand_files = APIRouter(include_in_schema=False)


# --- settings -------------------------------------------------------------


@domain.get("", response_model=DomainRead | None)
async def get_domain(tenant: TenantDependency):
    """The own address of the centre, and what has to be written in its DNS."""
    row = await service.find_domain(tenant.session)
    return row and await service.describe(row)


@domain.put("", response_model=DomainRead)
async def choose_domain(data: DomainInput, tenant: TenantDependency):
    """Another name replaces the one before: that one stops working."""
    return await service.describe(await service.choose(tenant, data.name))


@domain.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def remove_domain(tenant: TenantDependency) -> None:
    await service.remove(tenant)


@domain.post("/check", response_model=DomainRead)
async def check_domain(tenant: TenantDependency):
    """Look now whether the records are there. It happens by itself as well."""
    return await service.describe(await service.check_now(tenant))


# --- for everybody: on the address of a centre Tizm bears its name ---------


async def _here(request: Request, session: SessionDependency) -> Centre | None:
    own = own_of(request)
    if own is None:
        return None
    statement = select(Centre).where(Centre.id == own.centre_id, Centre.is_active)
    return (await session.exec(statement)).first()


Here = Annotated[Centre | None, Depends(_here)]


@brand.get("", response_model=Brand | None)
async def get_brand(request: Request, centre: Here, session: SessionDependency):
    """Nothing: this is our own address."""
    if centre is None:
        return None
    site = await find_published(session, own=own_of(request))
    return {**centre.model_dump(), "logo_url": centre.logo_url, "has_site": bool(site)}


@brand_files.get("/manifest.json")
async def get_manifest(centre: Here) -> Response:
    if centre is None:
        raise not_found("Page")
    sizes = (("192", "any"), ("512", "any"), ("maskable", "maskable"))
    content = {
        "id": "/",
        "name": centre.name,
        "short_name": centre.name[:12].strip(),
        "lang": "uz",
        "start_url": "/today",
        "scope": "/",
        "display": "standalone",
        "theme_color": COLOURS[centre.colour],
        "background_color": "#f4f7fe",
        "icons": [
            {
                "src": f"/icon-{name}.png",
                "sizes": "512x512" if name == "maskable" else f"{name}x{name}",
                "type": "image/png",
                "purpose": purpose,
            }
            for name, purpose in sizes
        ],
    }
    return JSONResponse(
        content,
        media_type="application/manifest+json",
        headers={"Cache-Control": "no-cache"},
    )


SIZES = {"192": 192, "512": 512, "maskable": 512, "apple": 180}


async def _draw(centre: Centre, session: SessionDependency, name: str) -> bytes:
    logo = await find_logo(session, centre.logo_id) if centre.logo_id else None
    return await run_in_threadpool(
        icons.draw,
        logo.content if logo else None,
        centre.name,
        centre.colour,
        SIZES[name],
        name in ("maskable", "apple"),
    )


# The address stays the same when the logo changes, so nobody keeps it for long.
FOR_AN_HOUR = {"Cache-Control": "public, max-age=3600"}


@brand_files.get("/icon.svg")
async def get_tab_icon(centre: Here, session: SessionDependency) -> Response:
    if centre is None:
        raise not_found("Page")
    svg = icons.as_svg(await _draw(centre, session, "192"))
    headers = {
        **FOR_AN_HOUR,
        "Content-Security-Policy": "default-src 'none'; img-src data:",
    }
    return Response(svg, media_type="image/svg+xml", headers=headers)


@brand_files.get("/icon-{name}.png")
async def get_icon(name: str, centre: Here, session: SessionDependency) -> Response:
    if centre is None or name not in SIZES:
        raise not_found("Page")
    png = await _draw(centre, session, name)
    return Response(png, media_type="image/png", headers=FOR_AN_HOUR)
