import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm

from apps.auth import codes, service
from apps.auth.schemas import (
    CodeInput,
    CodeLoginInput,
    CurrentCentre,
    CurrentUser,
    LoginInput,
    LoginWays,
    Me,
    PasswordInput,
    SwitchInput,
    Token,
)
from apps.auth.security import revoke
from apps.auth.session import (
    COOKIE,
    LIFETIME,
    TokenDependency,
    clear_cookie,
    csrf_token,
    set_cookie,
)
from apps.auth.tenancy import EVERYBODY, TenantDependency
from apps.brand.hosts import own_of
from apps.calls.service import get_line
from apps.centre.service import get_settings
from apps.db.session import SessionDependency
from apps.errors import ApiError, ErrorCode
from apps.messaging.channels import has_telegram
from apps.schemas import Reference
from apps.settings import settings

# Works without a token. Everything else in the API requires one (apps/routes.py).
public_router = APIRouter()
router = APIRouter(dependencies=[EVERYBODY])


Form = Annotated[OAuth2PasswordRequestForm, Depends()]


def _address(request: Request) -> str:
    return request.client.host if request.client else ""


def _here(request: Request) -> uuid.UUID | None:
    """On the own address of a centre only this centre can be entered."""
    own = own_of(request)
    return own.centre_id if own else None


# --- the browser: the token is in a cookie --------------------------------


@public_router.post("/session", status_code=status.HTTP_204_NO_CONTENT)
async def open_session(
    data: LoginInput, request: Request, response: Response, session: SessionDependency
) -> None:
    """Log in with a username or a phone number. `GET /auth/me` says who it is."""
    user = await service.log_in(session, _address(request), data.login, data.password)
    token = await service.issue_token(user, expires_in=LIFETIME, within=_here(request))
    set_cookie(response, token)
    await session.commit()


@public_router.get("/ways")
async def get_ways() -> LoginWays:
    """How people can log in here."""
    bot = settings.TELEGRAM_BOT_NAME if has_telegram() else None
    return LoginWays(telegram_bot=bot)


@public_router.post("/code", status_code=status.HTTP_204_NO_CONTENT)
async def ask_for_code(
    data: CodeInput, request: Request, tasks: BackgroundTasks
) -> None:
    """The bot sends a code. The answer is the same for a number we do not know.

    Somebody whom the bot does not know yet gets it when they open the bot.
    """
    if not has_telegram():
        raise ApiError(ErrorCode.TELEGRAM_OFF)
    await codes.check_limits(_address(request), data.phone_number)
    tasks.add_task(codes.send_code, data.phone_number)


@public_router.post("/session/code", status_code=status.HTTP_204_NO_CONTENT)
async def open_session_with_code(
    data: CodeLoginInput,
    request: Request,
    response: Response,
    session: SessionDependency,
) -> None:
    user = await service.log_in_with_code(
        session, _address(request), data.phone_number, data.code
    )
    token = await service.issue_token(
        user, expires_in=LIFETIME, by_code=True, within=_here(request)
    )
    set_cookie(response, token)
    await session.commit()


@router.put("/session", status_code=status.HTTP_204_NO_CONTENT)
async def change_session(
    data: SwitchInput,
    response: Response,
    token: TokenDependency,
    tenant: TenantDependency,
) -> None:
    """Go on in another centre, or in one of the roles of the same centre."""
    new = await service.issue_token(
        tenant.user,
        data.membership_id,
        data.role_id,
        LIFETIME,
        within=service.within_of(token),
    )
    await revoke(token)
    set_cookie(response, new)


@router.delete("/session", status_code=status.HTTP_204_NO_CONTENT)
async def close_session(response: Response, token: TokenDependency) -> None:
    await revoke(token)
    clear_cookie(response)


@router.put("/password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    data: PasswordInput,
    request: Request,
    response: Response,
    token: TokenDependency,
    tenant: TenantDependency,
) -> None:
    """This browser stays logged in, all other sessions of the person end."""
    await service.change_password(tenant, token, data)
    if COOKIE in request.cookies:
        new = await service.issue_token(
            tenant.user,
            tenant.id,
            expires_in=LIFETIME,
            within=service.within_of(token),
        )
        set_cookie(response, new)


# --- other clients: the token is in the Authorization header --------------


@public_router.post("/token")
async def log_in(form: Form, request: Request, session: SessionDependency) -> Token:
    """`username` is a username or a phone number."""
    user = await service.log_in(
        session, _address(request), form.username, form.password
    )
    token = await service.issue_token(user, within=_here(request))
    await session.commit()
    return Token(access_token=token)


@router.post("/switch")
async def switch(
    data: SwitchInput, token: TokenDependency, tenant: TenantDependency
) -> Token:
    """A token for another centre, or for one of the roles in the same centre."""
    within = service.within_of(token)
    new = await service.issue_token(
        tenant.user, data.membership_id, data.role_id, within=within
    )
    return Token(access_token=new)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def log_out(token: TokenDependency) -> None:
    """Revoke this token. Other sessions of the same person stay open."""
    await revoke(token)


@router.get("/me")
async def me(token: TokenDependency, tenant: TenantDependency) -> Me:
    rules = await get_settings(tenant.session)
    centre = tenant.centre
    return Me(
        user=CurrentUser.model_validate(tenant.user),
        membership_id=tenant.id,
        centre=CurrentCentre(
            id=centre.id,
            name=centre.name,
            logo_url=centre.logo_url,
            colour=centre.colour,
            uses_coins=rules.coins_per_lesson is not None,
            has_phone_line=await get_line(tenant.session) is not None,
            uses_assistant=rules.uses_assistant,
        ),
        roles=[Reference(id=role.id, name=role.name) for role in tenant.roles],
        permissions=sorted(tenant.permissions),
        branch_ids=None if tenant.branch_ids is None else sorted(tenant.branch_ids),
        own_groups_only=tenant.own_groups_only,
        extension=tenant.membership.extension,
        memberships=await service.memberships(tenant.user.id, service.within_of(token)),
        csrf_token=csrf_token(token),
        can_set_password=service.can_set_password(tenant.user, token),
        has_password=tenant.user.password_hash is not None,
    )
