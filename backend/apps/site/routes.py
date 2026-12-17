import uuid
from typing import Annotated, Any

from fastapi import (
    APIRouter,
    File,
    Form,
    Path,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from pydantic import ValidationError

from apps.auth.permissions import Permission
from apps.auth.tenancy import TenantDependency, can
from apps.brand.hosts import Own, own_of
from apps.centre.models import Centre
from apps.db.session import Scope, SessionDependency, enter_centre
from apps.errors import ApiError, ErrorCode, not_found
from apps.marketing.applications import PER_HOUR_IN_CAMPAIGN, slow_down
from apps.marketing.campaigns import find_by_code, receive
from apps.marketing.schemas import FormInput
from apps.pictures import MAX_BYTES, show
from apps.site import page, service
from apps.site.models import Site
from apps.site.schemas import PictureRead, SiteInput, SiteRead

site = APIRouter()
site_pictures = APIRouter()
pages = APIRouter(prefix="/c", include_in_schema=False)
own_pages = APIRouter(include_in_schema=False)

MANAGE = can(Permission.SITE_MANAGE)
Slug = Annotated[str, Path(max_length=40)]


def _read_site(tenant: TenantDependency, found: Site) -> dict[str, Any]:
    return {**found.model_dump(), "link": service.link_of(found, tenant.centre)}


@site.get("", response_model=SiteRead, dependencies=[MANAGE])
async def get_site(tenant: TenantDependency):
    """Before the first saving: a page to start from."""
    return _read_site(tenant, await service.get_site(tenant))


@site.put("", response_model=SiteRead, dependencies=[MANAGE])
async def save_site(data: SiteInput, tenant: TenantDependency):
    return _read_site(tenant, await service.save_site(tenant, data))


@site.post("/preview", response_class=HTMLResponse, dependencies=[MANAGE])
async def preview(data: SiteInput, tenant: TenantDependency):
    """The page as it would be. Nothing is stored."""
    draft = await service.check_page(tenant, data)
    found = await service.get_content(tenant.session, tenant.centre, draft)
    return page.draw(found)


@site.post(
    "/pictures",
    response_model=PictureRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[MANAGE],
)
async def add_picture(tenant: TenantDependency, file: Annotated[UploadFile, File()]):
    """PNG, JPEG or WebP. Those that are on no saved page are deleted after a day."""
    return await service.add_picture(tenant, await file.read(MAX_BYTES + 1))


@site_pictures.get("/{picture_id}", response_class=Response, include_in_schema=False)
async def get_picture(picture_id: uuid.UUID, session: SessionDependency) -> Response:
    found = await service.find_picture(session, picture_id)
    if found is None:
        raise not_found("Picture")
    return show(found)


# --- for everybody: not a part of the API ---------------------------------


@pages.get("/-/{name}")
async def get_font(name: str) -> Response:
    if name not in page.FONTS:
        raise not_found("Page")
    return FileResponse(
        page.HERE / "static" / name,
        media_type="font/woff2",
        headers={"Cache-Control": f"public, max-age={page.FOR_A_MONTH}"},
    )


async def _open(
    session: SessionDependency, slug: str | None, own: Own | None
) -> service.Content | None:
    found = await service.find_published(session, slug, own)
    if found is None:
        return None
    site, centre = found
    await enter_centre(session, Scope(centre.id))
    return await service.get_content(session, centre, site)


@own_pages.get("/")
async def show_first_page(
    request: Request,
    session: SessionDependency,
    came_from: Annotated[str, Query(alias="from")] = "",
) -> Response:
    """Of the own address of a centre. At our address the landing stands there."""
    own = own_of(request)
    if own is None:
        raise not_found("Page")
    content = await _open(session, None, own)
    if content is None:
        return RedirectResponse("/login", status.HTTP_302_FOUND)
    return page.show(page.draw(content, page.Answer(came_from=came_from[:30])))


@pages.get("/{slug}")
async def show_page(
    slug: Slug,
    request: Request,
    session: SessionDependency,
    came_from: Annotated[str, Query(alias="from")] = "",
    sent: bool = False,
) -> Response:
    content = await _open(session, slug, own_of(request))
    if content is None:
        return page.show_missing()
    answer = page.Answer(came_from=came_from[:30], is_sent=sent)
    return page.show(page.draw(content, answer))


def _read(answer: page.Answer, content: service.Content) -> FormInput | None:
    """What is wrong is written next to the field."""
    try:
        return FormInput(name=answer.name, phone_number=answer.phone_number)
    except ValidationError as error:
        language = content.site.language
        for problem in error.errors():
            where = problem["loc"][0]
            word = "wrong_name" if where == "name" else "wrong_phone"
            answer.wrong[where] = page.say(word, language)
        return None


async def _receive(
    session: SessionDependency,
    centre: Centre,
    content: service.Content,
    answer: page.Answer,
    data: FormInput,
) -> None:
    found = await find_by_code(session, answer.came_from) if answer.came_from else None
    is_ours = found is not None and found.centre.id == centre.id
    chosen = {str(row.id): row.id for row in (*content.courses, *content.branches)}
    await receive(
        session,
        name=data.name,
        phone_number=data.phone_number,
        campaign=found.campaign if is_ours else None,
        friend=found.friend if is_ours else None,
        course_id=chosen.get(answer.course_id),
        branch_id=chosen.get(answer.branch_id),
    )


@pages.post("/{slug}")
async def apply(
    slug: Slug,
    request: Request,
    session: SessionDependency,
    name: Annotated[str, Form(max_length=200)] = "",
    phone_number: Annotated[str, Form(max_length=50)] = "",
    course_id: Annotated[str, Form(max_length=40)] = "",
    branch_id: Annotated[str, Form(max_length=40)] = "",
    came_from: Annotated[str, Form(max_length=30)] = "",
    website: Annotated[str, Form()] = "",
) -> Response:
    """An application. It works without scripts: the answer is a page again."""
    content = await _open(session, slug, own_of(request))
    if content is None:
        return page.show_missing()
    answer = page.Answer(
        name=name.strip(),
        phone_number=phone_number.strip(),
        course_id=course_id,
        branch_id=branch_id,
        came_from=came_from,
    )
    data = _read(answer, content)
    if data is None:
        return page.show(page.draw(content, answer), 422)
    try:
        await slow_down(request, f"site {slug}", PER_HOUR_IN_CAMPAIGN)
        if not website:  # otherwise a robot: let it think that it has succeeded
            await _receive(session, content.centre, content, answer, data)
    except ApiError as error:
        if error.code not in (
            ErrorCode.TOO_MANY_ATTEMPTS,
            ErrorCode.APPLICATIONS_CLOSED,
        ):
            raise
        is_busy = error.code == ErrorCode.TOO_MANY_ATTEMPTS
        word = "wait" if is_busy else "closed"
        answer.wrong["form"] = page.say(word, content.site.language)
        return page.show(page.draw(content, answer), error.status_code)
    # Loading the page anew must not send the application again.
    return RedirectResponse(f"/c/{slug}?sent=1#form", status.HTTP_303_SEE_OTHER)
