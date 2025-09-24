from fastapi import APIRouter, HTTPException, status

from apps.dependencies import SessionDependency, CommonParametersDependency

from .schemas import UserCreateSchema, UserUpdateSchema, UserReadSchema
from .service import UserService


router = APIRouter()


@router.get("/", response_model=list[UserReadSchema])
async def get_all_users(
    session: SessionDependency, 
    commons: CommonParametersDependency
) -> list[UserReadSchema] | None:
    users = await UserService.get_all_users(session, commons)
    return users

@router.get("/ceos", response_model=list[UserReadSchema])
async def get_all_ceos(
    session: SessionDependency,
    commons: CommonParametersDependency
) -> list[UserReadSchema] | None:
    
    ceos = await UserService.get_all_ceos(session, commons)

    return ceos


@router.get("/{user_id}", response_model=UserReadSchema)
async def get_user_by_id(
    user_id: str, 
    session: SessionDependency
) -> UserReadSchema | None:
    user = await UserService.get_user_by_id(user_id, session)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="User not found"
        )

    return user


@router.put("/{user_id}", response_model=UserReadSchema)
async def update_user(
    user_id: str, 
    user_data: UserUpdateSchema, 
    session: SessionDependency
) -> UserReadSchema | None:
    user = await UserService.update_user(user_id, user_data, session)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="User not found"
        )

    return user

@router.post(
    "/", 
    response_model=UserReadSchema, 
    status_code=status.HTTP_201_CREATED
)
async def create_user(
    user_data: UserCreateSchema, 
    session: SessionDependency
) -> UserReadSchema | dict:
    
    user = await UserService.create_user(user_data, session)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, 
            detail="Password is required"
        )

    return user

