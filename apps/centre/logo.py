"""The logo of a centre. It stands in the menu next to the name of the centre."""

import uuid

from sqlmodel import delete, select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps.auth.tenancy import Tenant
from apps.centre.models import CentreLogo
from apps.crud import save
from apps.errors import ApiError, ErrorCode

# The browser makes it small before sending (frontend: settings/logo.tsx).
MAX_BYTES = 300 * 1024


def kind_of(content: bytes) -> str | None:
    """By what is inside, whatever the file is called.

    No SVG: it can carry a script, and it would run on our own address.
    """
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    return None


async def _forget(tenant: Tenant) -> None:
    await tenant.session.exec(
        delete(CentreLogo).where(CentreLogo.centre_id == tenant.centre.id)
    )


async def set_logo(tenant: Tenant, content: bytes) -> None:
    if len(content) > MAX_BYTES:
        raise ApiError(ErrorCode.FILE_TOO_LARGE)
    media_type = kind_of(content)
    if media_type is None:
        raise ApiError(ErrorCode.NOT_A_PICTURE)
    await _forget(tenant)
    logo = CentreLogo(content=content, media_type=media_type)
    await save(tenant.session, logo, commit=False)
    tenant.centre.logo_id = logo.id
    await save(tenant.session, tenant.centre)


async def remove_logo(tenant: Tenant) -> None:
    await _forget(tenant)
    tenant.centre.logo_id = None
    await save(tenant.session, tenant.centre)


async def find_logo(session: AsyncSession, logo_id: uuid.UUID) -> CentreLogo | None:
    """A logo is no secret, so the session is not bound to a centre."""
    return (
        await session.exec(select(CentreLogo).where(CentreLogo.id == logo_id))
    ).first()
