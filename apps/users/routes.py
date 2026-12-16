from fastapi import APIRouter, HTTPException, status

from apps.auth.dependencies import ACCOUNT_READERS, ACCOUNTS
from apps.auth.tenancy import OwnedUser, TenantDependency
from apps.centre.models import Centre
from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.types import UserTypes

from .models import Users
from .schemas import UserCreateSchema, UserReadSchema, UserUpdateSchema
from .service import UserService

router = APIRouter()


def _protect_ceo(actor: Users, new_title: str | None, target: Users | None) -> None:
    """A centre has exactly one CEO, and only the CEO may edit that account."""
    target_is_ceo = target is not None and target.title == UserTypes.CEO
    becomes_ceo = new_title == UserTypes.CEO

    if target_is_ceo != becomes_ceo or (target_is_ceo and actor.id != target.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The CEO account cannot be assigned or changed here",
        )


@router.get("/", response_model=list[UserReadSchema], dependencies=[ACCOUNT_READERS])
async def get_all_users(
    session: SessionDependency,
    commons: CommonParametersDependency,
    tenant: TenantDependency,
):
    return await UserService.get_all(session, commons, tenant.owns(Users))


@router.get(
    "/ceos", response_model=list[UserReadSchema], dependencies=[ACCOUNT_READERS]
)
async def get_all_ceos(
    session: SessionDependency,
    commons: CommonParametersDependency,
    tenant: TenantDependency,
):
    return await UserService.get_all(
        session, commons, tenant.owns(Users), Users.title == UserTypes.CEO
    )


@router.get(
    "/{user_id}", response_model=UserReadSchema, dependencies=[ACCOUNT_READERS]
)
async def get_user_by_id(user: OwnedUser):
    return user


@router.put("/{user_id}", response_model=UserReadSchema, dependencies=[ACCOUNTS])
async def update_user(
    user: OwnedUser,
    user_data: UserUpdateSchema,
    session: SessionDependency,
    tenant: TenantDependency,
):
    await tenant.check((Centre, user_data.centre_id))
    _protect_ceo(tenant.user, user_data.title, user)
    return await UserService.update(user.id, user_data, session)


@router.post(
    "/",
    response_model=UserReadSchema,
    status_code=status.HTTP_201_CREATED,
    dependencies=[ACCOUNTS],
)
async def create_user(
    user_data: UserCreateSchema,
    session: SessionDependency,
    tenant: TenantDependency,
):
    await tenant.check((Centre, user_data.centre_id))
    _protect_ceo(tenant.user, user_data.title, None)
    return await UserService.create(user_data, session)
