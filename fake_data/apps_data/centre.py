from faker import Faker
from sqlmodel.ext.asyncio.session import AsyncSession

from apps.db.engine import engine

from apps.centre.models import Centre

fake = Faker()


async def generate_fake_centre():

    async with AsyncSession(engine) as session:
        
        for _ in range(10):
            centre = Centre(
                name=fake.company()[:20],
                phone=fake.phone_number(),
                description=fake.text(max_nb_chars=50)
            )
            session.add(centre)

        await session.commit()
