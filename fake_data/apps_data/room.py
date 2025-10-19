from random import randint

from faker import Faker
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps.db.engine import engine

from apps.branch.models import Branch
from apps.room.models import Room


fake = Faker()


async def generate_fake_room():
    async with AsyncSession(engine) as session:

        statement = select(Branch)
        branches = await session.exec(statement)
        branches = branches.all()

        for branch in branches:

            count_of_rooms = randint(1, 5)

            for _ in range(count_of_rooms):
                room = Room(
                    name=fake.color_name()[:30],
                    capacity=randint(10, 50),
                    branch_id=branch.id
                )
                session.add(room)
        await session.commit()

