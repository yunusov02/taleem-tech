from collections.abc import Hashable

from fastapi.concurrency import run_in_threadpool

from apps.auth.tenancy import Tenant
from apps.crud import one_at_a_time
from apps.enrollment.discounts import give_siblings
from apps.errors import ApiError, ErrorCode
from apps.imports.importers import IMPORTERS, Importer
from apps.imports.row import Row
from apps.imports.schemas import ImportKind, ImportResult
from apps.imports.workbook import Language, read_sheet, write_template

SHOWN_ERRORS = 200


async def make_template(tenant: Tenant, kind: ImportKind, language: Language) -> bytes:
    importer = IMPORTERS[kind](tenant, language)
    tenant.require(importer.permission)
    await importer.prepare()
    columns = [c for c in importer.columns if c.key not in _forbidden(importer)]
    return await run_in_threadpool(
        write_template, importer.title[language], columns, language
    )


def _forbidden(importer: Importer) -> list[str]:
    return [
        key for key, need in importer.needs.items() if not importer.tenant.can(need)
    ]


async def run(
    tenant: Tenant,
    kind: ImportKind,
    content: bytes,
    *,
    check_only: bool,
    language: Language = "uz",
) -> ImportResult:
    """Load the whole file or, if one row is wrong, nothing.

    A check does exactly the same work and then takes it back. So what it promises is
    what happens: also a full group, or a teacher with two lessons at the same time.
    """
    importer = IMPORTERS[kind](tenant, language)
    tenant.require(importer.permission)
    session = tenant.session
    # A double click must not load a file twice: the second one finds the rows.
    await one_at_a_time(session, f"import {kind.value}")
    await importer.prepare()
    sheet = await run_in_threadpool(read_sheet, content, importer.columns, language)

    names = {column.key: column.name(language) for column in importer.columns}
    titles = names | sheet.titles
    rows = [Row(number, cells, titles) for number, cells in sheet.rows]
    forbidden = _forbidden(importer)
    for row in rows:
        for key in filter(row.has, forbidden):
            row.problem(key, ErrorCode.FORBIDDEN)
    data = {row: parsed for row in rows if (parsed := importer.read(row))}
    if data:
        await _find_repeated(importer, data)
    for row, parsed in data.items():
        if not row.errors:
            try:
                async with session.begin_nested():
                    await importer.load(parsed)
            except ApiError as error:
                row.refused(error)

    errors = [error for row in rows for error in row.errors]
    if errors or check_only:
        await session.rollback()
    else:
        await session.commit()
        await give_siblings(session)
    return ImportResult(
        total=len(rows),
        created=0 if errors or check_only else len(rows),
        errors_total=len(errors),
        errors=errors[:SHOWN_ERRORS],
        ignored_columns=sheet.ignored,
        sums=importer.sums(data.values()),
    )


async def _find_repeated(importer: Importer, data: dict[Row, object]) -> None:
    known = await importer.known(list(data.values()))
    seen: dict[Hashable, int] = {}
    for row, parsed in data.items():
        keys = importer.keys(parsed)
        first = next((seen[key] for key in keys if key in seen), None)
        if not known.isdisjoint(keys):
            row.problem(None, importer.already)
        elif first is not None:
            row.problem(None, ErrorCode.ROW_REPEATED, row=first)
        seen.update(dict.fromkeys(keys - seen.keys(), row.number))
