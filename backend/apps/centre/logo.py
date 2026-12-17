"""The logo of a centre. It stands in the menu next to the name of the centre."""

import uuid

from sqlmodel import delete, select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps.auth.tenancy import Tenant
from apps.centre.models import CentreLogo
from apps.crud import save
from apps.pictures import check_picture


async def _forget(tenant: Tenant) -> None:
    await tenant.session.exec(
        delete(CentreLogo).where(CentreLogo.centre_id == tenant.centre.id)
    )


async def set_logo(tenant: Tenant, content: bytes) -> None:
    media_type = check_picture(content)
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
