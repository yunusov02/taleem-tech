from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from apps.db.commands import custom_select, custom_update, custom_delete
from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.settings import pwd_context
from .models import Users
from .schemas import UserCreateSchema, UserUpdateSchema, UserReadSchema
from apps.types import UserTypes



class UserService:

    @classmethod
    async def get_all_users(
        cls, 
        session: SessionDependency, 
        commons: CommonParametersDependency
    ) -> list[Users]:
        
        statement = custom_select(Users, commons)
        users = await session.exec(statement)
        return users.all()
    
    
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
    async def get_user_by_id(
        cls, 
        user_id: str, 
        session: SessionDependency
    ) -> Users | None:
        
        statement = custom_select(Users, None, Users.id == user_id)
        user = await session.exec(statement)
        return user.first()
    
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
    async def create_user(
        cls, 
        user_data: UserCreateSchema, 
        session: SessionDependency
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
                detail=f"Threre are already a user with same username{e}"
            )

        return user    
    

    @classmethod
    async def update_user(
        cls, 
        user_id: str, 
        user_data: UserUpdateSchema, 
        session: SessionDependency
    ) -> Users | None:
        
        user_to_update = await cls.get_user_by_id(user_id, session)
        
        if not user_to_update:
            return None
        
        user_data_dict = user_data.model_dump()

        for key, value in user_data_dict.items():
            setattr(user_to_update, key, value)
        
        custom_update(user_to_update)
        session.commit()
        await session.refresh(user_to_update)
        return user_to_update
    
    
    @classmethod
    async def delete_user(
        cls, 
        user_id: str, 
        session: SessionDependency
    ) -> bool | None:
    
        user_to_delete = await cls.get_user_by_id(user_id, session)
        
        if not user_to_delete:
            return None
        
        custom_delete(user_to_delete)
        await session.commit()
        return True
    
    @classmethod
    def get_password_hash(cls, password: str) -> str:
        return pwd_context.hash(password)
