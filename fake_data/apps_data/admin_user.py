from faker import Faker
from sqlmodel.ext.asyncio.session import AsyncSession

from apps.db.engine import engine

from apps.auth.utils import get_password_hash
from apps.admin.models import AdminUser

faker = Faker()


async def generate_fake_admin():
    async with AsyncSession(engine) as session:

        adminuser = AdminUser(
            first_name="Admin",
            last_name="User",
            username="admin",
            password_hash=get_password_hash("12345"),
            email="englishisakovich@gmail.com"
        )


        session.add(adminuser)
        await session.commit()
        await session.refresh(adminuser)

