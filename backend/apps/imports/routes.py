from typing import Annotated

from fastapi import APIRouter, File, Query, Response, UploadFile

from apps.auth.tenancy import TenantDependency, can
from apps.imports import service
from apps.imports.importers import IMPORTERS
from apps.imports.schemas import ImportKind, ImportResult
from apps.imports.workbook import MAX_BYTES, Language

router = APIRouter()

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
# The service asks for the permission of the kind that was chosen.
ANY_KIND = can(*(importer.permission for importer in IMPORTERS.values()))


@router.get(
    "/template",
    response_class=Response,
    responses={200: {"content": {XLSX: {}}}},
    dependencies=[ANY_KIND],
)
async def get_template(
    kind: ImportKind, tenant: TenantDependency, language: Language = "uz"
):
    """An empty Excel table with the lists of this centre to choose from."""
    content = await service.make_template(tenant, kind, language)
    name = f"tizm-{kind.value}.xlsx"
    return Response(
        content,
        media_type=XLSX,
        headers={"Content-Disposition": f"attachment; filename={name}"},
    )


@router.post("", response_model=ImportResult, dependencies=[ANY_KIND])
async def import_file(
    kind: ImportKind,
    tenant: TenantDependency,
    file: Annotated[UploadFile, File()],
    check_only: Annotated[
        bool, Query(description="Show what is wrong, change nothing")
    ] = True,
    language: Language = "uz",
):
    """All rows or none. Errors in rows are an answer, not a failure: 200."""
    content = await file.read(MAX_BYTES + 1)
    return await service.run(
        tenant, kind, content, check_only=check_only, language=language
    )
