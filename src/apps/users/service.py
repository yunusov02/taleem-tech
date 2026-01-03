from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError

from src.core.dependencies import CommonParametersDependency, SessionDependency
from src.core.errors import ResourceNotFound
from src.core.service import BaseService
from src.core.settings import pwd_context
from src.core.types import UserTypes
from src.db.commands import custom_delete, custom_select, custom_update

from .models import Users
from .schemas import (
    UserCreateSchema,
    UserPasswordChangeSchema,
    UserReadSchema,
    UserUpdateSchema,
)


class UserService(BaseService[Users, UserCreateSchema, UserUpdateSchema]):

    model = Users

    @classmethod
    async def create(
        cls, user_data: UserCreateSchema, session: SessionDependency
    ) -> Users | None:

        user_data_dict = user_data.model_dump()

        if "password" not in user_data_dict:
            return None

        hashed_password = cls.get_password_hash(user_data_dict.pop("password"))
        user = Users(**user_data_dict, password_hash=hashed_password)

        try:
            session.add(user)
            await session.commit()
            await session.refresh(user)
        except IntegrityError as e:
            await session.rollback()
            HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Threre are already a user with same username{e}",
            )

        return user

    @classmethod
    async def get_users_by_centre(
        cls,
        centre_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
        title: UserTypes | None = None,
    ) -> list[Users]:

        statement = custom_select(
            Users,
            commons,
            Users.centre_id == centre_id,
            Users.title == title if title is not None else True,
        )

        users = await session.exec(statement)
        return users.all()

    @classmethod
    async def get_user_by_email(
        cls, email: str, session: SessionDependency
    ) -> Users | None:

        statement = custom_select(Users, None, Users.email == email)
        user = await session.exec(statement)
        return user.first()

    @classmethod
    async def get_user_by_phone_number(
        cls, phone_number: str, session: SessionDependency
    ) -> Users | None:

        statement = custom_select(Users, None, Users.phone_number == phone_number)
        user = await session.exec(statement)
        return user.first()

    @classmethod
    async def get_user_by_username(
        cls, username: str, session: SessionDependency
    ) -> Users | None:

        statement = custom_select(Users, None, Users.username == username)
        user = await session.exec(statement)
        return user.first()

    @classmethod
    async def get_all_ceos(
        cls, session: SessionDependency, commons: CommonParametersDependency
    ) -> list[Users] | None:

        statement = custom_select(Users, commons, Users.title == UserTypes.CEO)
        ceos = await session.exec(statement)
        return ceos.all()

    @classmethod
    async def get_ceo_by_centre(
        cls, centre_id: str, session: SessionDependency
    ) -> Users | None:

        statement = custom_select(
            Users, None, Users.centre_id == centre_id, Users.title == UserTypes.CEO
        )

        ceo = await session.exec(statement)

        return ceo.first()

    @classmethod
    def get_password_hash(cls, password: str) -> str:
        return pwd_context.hash(password)

    @classmethod
    def verify_password(cls, plain_password: str, hashed_password: str) -> bool:
        """Verify a plaintext password against a hashed password."""
        return pwd_context.verify(plain_password, hashed_password)

    @classmethod
    async def change_password(
        cls, data: UserPasswordChangeSchema, session: SessionDependency
    ) -> Users:

        user = await cls.get_by_id(data.id, session)

        if user is None:
            raise ResourceNotFound("User")

        if not cls.verify_password(
            plain_password=data.old_password, hashed_password=user.password_hash
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="Password didn't match"
            )

        if cls.verify_password(
            plain_password=data.new_password, hashed_password=user.password_hash
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="New password cannot be same as old password",
            )

        user.password_hash = cls.get_password_hash(data.new_password)

        return await super().update(user.id, user, session)
