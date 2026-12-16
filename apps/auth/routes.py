from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm

from apps.auth import service
from apps.auth.schemas import CurrentUser, Me, SwitchInput, Token
from apps.auth.security import revoke
from apps.auth.tenancy import EVERYBODY, TenantDependency, TokenDependency
from apps.db.session import SessionDependency
from apps.schemas import Reference

# Works without a token. Everything else in the API requires one (apps/routes.py).
public_router = APIRouter()
router = APIRouter(dependencies=[EVERYBODY])


@public_router.post("/token")
async def log_in(
    form: Annotated[OAuth2PasswordRequestForm, Depends()], session: SessionDependency
) -> Token:
    """`username` is a username or a phone number."""
    user = await service.authenticate(session, form.username, form.password)
    if user is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = await service.issue_token(user.id)
    await session.commit()
    return Token(access_token=token)


@router.post("/switch")
async def switch(data: SwitchInput, tenant: TenantDependency) -> Token:
    """A token for another centre, or for one of the roles in the same centre."""
    token = await service.issue_token(tenant.user.id, data.membership_id, data.role_id)
    return Token(access_token=token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def log_out(token: TokenDependency) -> None:
    """Revoke this token. Other sessions of the same person stay open."""
    await revoke(token)


@router.get("/me")
async def me(tenant: TenantDependency) -> Me:
    return Me(
        user=CurrentUser.model_validate(tenant.user),
        membership_id=tenant.id,
        centre=Reference.model_validate(tenant.centre),
        roles=[Reference(id=role.id, name=role.name) for role in tenant.roles],
        permissions=sorted(tenant.permissions),
        branch_ids=None if tenant.branch_ids is None else sorted(tenant.branch_ids),
        own_groups_only=tenant.own_groups_only,
        memberships=await service.memberships(tenant.user.id),
    )
