from datetime import datetime, timedelta
import random
from sqlmodel.ext.asyncio.session import AsyncSession
from apps.branch.models import Branch
from apps.centre.models import Centre
from apps.course.models import Course
from apps.db.engine import engine

from sqlmodel import select

from faker import Faker

from apps.marketing.models import LeadLifeCycle, Leads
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

                stop_status = random.choice(list(LeadStatus))

                lead = Leads(
                    course=random.choice(courses),
                    branch=random.choice(branches),
                    author=random.choice(admin),
                    source=random.choice(list(LeadSource)),
                    phone_number=faker.phone_number(),
                    name=faker.name(),
                    notes=faker.paragraph(nb_sentences=3),
                    status=stop_status 
                )

                session.add(lead)
                await session.flush()

                # Create lifecycle records showing progression to stop_status
                old_status = LeadStatus.NEW
                new_status = LeadStatus.NEW

                # Create initial lifecycle record (NEW, NEW)
                session.add(
                    LeadLifeCycle(
                        lead_id=lead.id,
                        old_status=old_status,
                        new_status=new_status
                    )
                )

                # Progress through statuses until reaching stop_status
                while new_status != stop_status:
                    old_status = new_status
                    new_status = LeadStatus.next_status(old_status)
                    
                    # Create lifecycle record for this transition
                    session.add(
                        LeadLifeCycle(
                            lead_id=lead.id,
                            old_status=old_status,
                            new_status=new_status
                        )
                    )
                    
                    # Break if we've reached the stop status or converted
                    if new_status == stop_status or new_status == LeadStatus.CONVERTED:
                        break


        await session.commit()


