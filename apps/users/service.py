from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from apps.db.commands import custom_select, custom_update, custom_delete
from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.settings import pwd_context
from apps.service import BaseService
from .models import Users
from .schemas import UserCreateSchema, UserUpdateSchema, UserReadSchema
from apps.types import UserTypes



class UserService(BaseService[Users, UserCreateSchema, UserUpdateSchema]):
    
    model = Users 

    @classmethod
    async def get_users_by_centre(
        cls, 
        centre_id: str, 
        session: SessionDependency, 
        commons: CommonParametersDependency
    ) -> list[Users]:
        
        statement = custom_select(Users, commons, Users.centre_id == centre_id)
        users = await session.exec(statement)
        return users.all()
    

    @classmethod
    async def get_user_by_email(
        cls, 
        email: str, 
        session: SessionDependency
    ) -> Users | None:
        
        statement = custom_select(Users, None, Users.email == email)
        user = await session.exec(statement)
        return user.first()
    
    
    @classmethod
    async def get_user_by_phone_number(
        cls, 
        phone_number: str, 
        session: SessionDependency
    ) -> Users | None:
        
        statement = custom_select(Users, None, Users.phone_number == phone_number)
        user = await session.exec(statement)
        return user.first()
    

    @classmethod
    async def get_user_by_username(
        cls, 
        username: str, 
        session: SessionDependency
    ) -> Users | None:
        
        statement = custom_select(Users, None, Users.username == username)
        user = await session.exec(statement)
        return user.first()
    

    @classmethod
    async def get_all_ceos(
        cls, 
        session: SessionDependency,
        commons: CommonParametersDependency
    ) -> list[Users] | None:
    
        statement = custom_select(Users, commons, Users.title == UserTypes.CEO)
        ceos = await session.exec(statement)
        return ceos.all()
    
    
    @classmethod
    async def get_ceo_by_centre(
        cls, 
        centre_id: str, 
        session: SessionDependency
    ) -> Users | None:

        statement = custom_select(
            Users, 
            None, 
            Users.centre_id == centre_id, 
            Users.title == UserTypes.CEO
        )

        ceo = await session.exec(statement)

        return ceo.first()
    
    
    @classmethod
    def get_password_hash(cls, password: str) -> str:
        return pwd_context.hash(password)
