import os
from dotenv import load_dotenv

from sqlmodel import SQLModel
from sqlalchemy.ext.asyncio import create_async_engine
from sqlmodel.ext.asyncio.session import AsyncSession
from sqlalchemy.ext.asyncio import async_sessionmaker

from apps.settings import settings

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")


# PRINT DATABASE QUERY
# engine = create_async_engine(url=settings.database_url, echo=True)


engine = create_async_engine(url=settings.database_url, echo=False)


AsyncSessionLocal = async_sessionmaker(
    engine, expire_on_commit=False, class_=AsyncSession
)


async def create_db_and_tables():

    print("Started to create tables")

    from apps.centre.models import Centre
    from apps.branch.models import Branch
    from apps.room.models import Room
    from apps.course.models import Course
    from apps.student.models import Student, StudentInfo
    from apps.users.models import Users

    # print(SQLModel.metadata.tables.keys())

    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)

    print("Ending to create database")
