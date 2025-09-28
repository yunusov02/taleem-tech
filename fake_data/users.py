from datetime import datetime
from random import randint, choice
from faker import Faker
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps.db.engine import engine

from apps.centre.models import Centre
from apps.users.models import Users
from apps.types import UserTypes

faker = Faker()

from .common import _fake_uzb_phone


async def generate_fake_users():
    async with AsyncSession(engine) as session:

        statement = select(Centre)
        
        centres = await session.exec(statement)

        for centre in centres.all():
            for type in UserTypes:

                if type == UserTypes.CEO:
                    count_of_users = 1
                else:
                    count_of_users = randint(3, 7) if type == UserTypes.TEACHER else randint(1, 2)

                for _ in range(count_of_users):
                    try:
                        user = Users(
                            first_name=faker.first_name(),
                            last_name=faker.last_name(),
                            username=faker.unique.user_name(),
                            password_hash=faker.password(
                                length=10,
                                special_chars=True,
                                digits=True,
                                upper_case=True,
                                lower_case=True
                            ),
                            email=faker.email(),
                            phone_number=_fake_uzb_phone(faker),
                            centre=centre,
                            title=type
                        )

                        session.add(user)
                        await session.commit()
                        await session.refresh(user)

                    except Exception as e:
                        await session.rollback()
                        print(f"⚠️ Skipped user due to error: {e}")
                        continue 



