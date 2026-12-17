import uuid
from typing import Annotated

from fastapi import APIRouter, File, Response, UploadFile, status
from sqlmodel import select

from apps.auth.permissions import Permission
from apps.auth.tenancy import EVERYBODY, TenantDependency, can, owned
from apps.centre import logo
from apps.centre.models import CentreSettings, CustomField
from apps.centre.schemas import (
    CentreRead,
    CentreUpdate,
    CustomFieldInput,
    CustomFieldRead,
    CustomFieldUpdate,
    SettingsRead,
    SettingsUpdate,
)
from apps.centre.service import get_settings
from apps.crud import apply, save, soft_delete
from apps.db.session import SessionDependency
from apps.errors import ApiError, ErrorCode, not_found
from apps.types import CustomFieldEntity, CustomFieldType

# New centres are created by the platform owner in /admin, not through the API.
centre = APIRouter()
logos = APIRouter()
custom_fields = APIRouter()

MANAGE = can(Permission.SETTINGS_MANAGE)
OwnedField = Annotated[CustomField, owned(CustomField, "field_id")]


@centre.get("", response_model=CentreRead, dependencies=[EVERYBODY])
async def get_centre(tenant: TenantDependency):
    return tenant.centre


@centre.patch("", response_model=CentreRead, dependencies=[MANAGE])
async def update_centre(data: CentreUpdate, tenant: TenantDependency):
    apply(tenant.centre, data)
    await save(tenant.session, tenant.centre)
    return tenant.centre


@centre.put("/logo", response_model=CentreRead, dependencies=[MANAGE])
async def change_logo(tenant: TenantDependency, file: Annotated[UploadFile, File()]):
    """PNG, JPEG or WebP. It replaces the one before."""
    await logo.set_logo(tenant, await file.read(logo.MAX_BYTES + 1))
    return tenant.centre


@centre.delete("/logo", response_model=CentreRead, dependencies=[MANAGE])
async def remove_logo(tenant: TenantDependency):
    await logo.remove_logo(tenant)
    return tenant.centre


# Without a token: a picture cannot send one, and a logo is not a secret.
@logos.get("/{logo_id}", response_class=Response, include_in_schema=False)
async def get_logo(logo_id: uuid.UUID, session: SessionDependency) -> Response:
    found = await logo.find_logo(session, logo_id)
    if found is None:
        raise not_found("Logo")
    return Response(
        found.content,
        media_type=found.media_type,
        headers={
            "Cache-Control": "public, max-age=31536000, immutable",
            "Content-Security-Policy": "default-src 'none'",
            "X-Content-Type-Options": "nosniff",
        },
    )


@centre.get("/settings", response_model=SettingsRead, dependencies=[EVERYBODY])
async def get_centre_settings(tenant: TenantDependency) -> CentreSettings:
    return await get_settings(tenant.session)


@centre.patch("/settings", response_model=SettingsRead, dependencies=[MANAGE])
async def update_settings(data: SettingsUpdate, tenant: TenantDependency):
    """New rules apply to lessons that are marked from now on."""
    settings = await get_settings(tenant.session)
    apply(settings, data)
    await save(tenant.session, settings)
    return settings


@custom_fields.get("", response_model=list[CustomFieldRead], dependencies=[EVERYBODY])
async def list_custom_fields(
    tenant: TenantDependency, entity: CustomFieldEntity | None = None
):
    statement = select(CustomField).order_by(
        CustomField.entity, CustomField.position, CustomField.created_at
    )
    if entity is not None:
        statement = statement.where(CustomField.entity == entity)
    return (await tenant.session.exec(statement)).all()


@custom_fields.post(
    "",
    response_model=CustomFieldRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[MANAGE],
)
async def create_custom_field(data: CustomFieldInput, tenant: TenantDependency):
    field = CustomField(**data.model_dump())
    await save(tenant.session, field)
    return field


@custom_fields.patch(
    "/{field_id}", response_model=CustomFieldRead, dependencies=[MANAGE]
)
async def update_custom_field(
    field: OwnedField, data: CustomFieldUpdate, tenant: TenantDependency
):
    apply(field, data)
    if (field.type is CustomFieldType.SELECT) != bool(field.options):
        raise ApiError(ErrorCode.FIELD_OPTIONS)
    await save(tenant.session, field)
    return field


@custom_fields.delete(
    "/{field_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[MANAGE]
)
async def delete_custom_field(field: OwnedField, tenant: TenantDependency) -> None:
    await soft_delete(tenant.session, field)
