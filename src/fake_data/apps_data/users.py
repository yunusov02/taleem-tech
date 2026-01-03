from datetime import datetime
from random import choice, randint

from faker import Faker
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.apps.auth.utils import get_password_hash
from src.apps.centre.models import Centre
from src.apps.users.models import Users
from src.core.types import UserTypes
from src.db.engine import engine

faker = Faker()

from .common import _fake_uzb_phone


async def generate_fake_users():
    async with AsyncSession(engine) as session:

        statement = select(Centre)

        centres = await session.exec(statement)

        for centre in centres.all():
            for ty in UserTypes:

                if ty == UserTypes.CEO:
                    count_of_users = 1
                else:
                    count_of_users = (
                        randint(3, 7) if ty == UserTypes.TEACHER else randint(1, 2)
                    )

                for _ in range(count_of_users):
                    try:
                        user = Users(
                            first_name=faker.first_name(),
                            last_name=faker.last_name(),
                            username=faker.unique.user_name(),
                            password_hash=get_password_hash("password"),
                            email=faker.email(),
                            phone_number=_fake_uzb_phone(faker),
                            centre=centre,
                            title=ty,
                        )

                        session.add(user)
                        await session.commit()
                        await session.refresh(user)

                    except Exception as e:
                        await session.rollback()
                        print(f"⚠️ Skipped user due to error: {e}")
                        continue
