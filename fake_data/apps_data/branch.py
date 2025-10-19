from random import randint

from faker import Faker
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps.db.engine import engine

from apps.centre.models import Centre
from apps.branch.models import Branch
from apps.types import UserTypes
from apps.users.models import Users


fake = Faker()

async def generate_fake_branch():

    async with AsyncSession(engine) as session:

        statement = select(Centre)
        centres = await session.exec(statement)
        centres = centres.all()

        statement = select(Users).where(Users.title == UserTypes.MANAGER)
        manager = await session.exec(statement)
        manager = manager.first()

        for centre in centres:

            count_of_branches = randint(1, 3)

            for _ in range(count_of_branches):

                branch = Branch(
                    name= f"{centre.name} - {fake.city()}"[:30],
                    location=fake.address(),
                    centre_id=centre.id,
                    manager=manager
                )

                session.add(branch)
            
        await session.commit()