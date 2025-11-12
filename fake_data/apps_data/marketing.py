from datetime import datetime, timedelta
import random
from sqlmodel.ext.asyncio.session import AsyncSession
from apps.branch.models import Branch
from apps.centre.models import Centre
from apps.course.models import Course
from apps.db.engine import engine

from sqlmodel import select

from faker import Faker

from apps.marketing.models import Leads
from apps.types import LeadSource, LeadStatus, UserTypes
from apps.users.models import Users


faker = Faker()

async def generate_fake_marketing_data():
    async with AsyncSession(engine) as session:
        
        centres = await session.exec(select(Centre))
        centres = centres.all()

        for centre in centres:

            courses = await session.exec(select(Course).where(Course.centre_id == centre.id))
            courses = courses.all()

            branches = await session.exec(select(Branch).where(Branch.centre_id == centre.id))
            branches = branches.all()

            admin = await session.exec(select(Users).where(Users.centre_id == centre.id).where(Users.title == UserTypes.ADMIN))
            admin = admin.all()

            for _ in range(50):
                
                lead = Leads(
                    course=random.choice(courses),
                    branch=random.choice(branches),
                    status=random.choice(list(LeadStatus)),
                    source=random.choice(list(LeadSource)),
                    phone_number=faker.phone_number(),
                    notes=faker.text(max_nb_chars=15),
                    author=random.choice(admin)
                )

                session.add(lead)

        await session.commit()


