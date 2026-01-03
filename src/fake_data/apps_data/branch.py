from random import choice, randint

from faker import Faker
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.apps.branch.models import Branch
from src.apps.centre.models import Centre
from src.apps.users.models import Users
from src.core.types import UserTypes
from src.db.engine import engine

fake = Faker()


async def generate_fake_branch():

    async with AsyncSession(engine) as session:

        statement = select(Centre)
        centres = await session.exec(statement)
        centres = centres.all()

        for centre in centres:

            count_of_branches = randint(1, 3)

            for _ in range(count_of_branches):

                statement = (
                    select(Users)
                    .where(Users.centre_id == centre.id)
                    .where(Users.title == UserTypes.MANAGER)
                )
                managers = await session.exec(statement)
                managers = managers.all()

                branch = Branch(
                    name=f"{centre.name} - {fake.city()}"[:30],
                    location=fake.address(),
                    centre_id=centre.id,
                    manager=choice(managers),
                )

                session.add(branch)

        await session.commit()
