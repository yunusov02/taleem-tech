import asyncio

from .apps_data.centre import generate_fake_centre
from .apps_data.branch import generate_fake_branch
from .apps_data.course import generate_fake_course
from .apps_data.room import generate_fake_room

from .apps_data.users import generate_fake_users
from .apps_data.students import generate_fake_students
from .apps_data.groups import generate_fake_groups
from .apps_data.studentgroups import generate_fake_student_groups

from .apps_data.hr import generate_fake_hr_data
from .apps_data.marketing import generate_fake_marketing_data
from .apps_data.finance import generate_fake_finance_data
from .apps_data.payments import generate_fake_payment_data
from .apps_data.lessons import generate_fake_lessons

async def main():

    print("\n\nGenerating fake data...\n\n")
    await generate_fake_centre()
    await generate_fake_users()
    await generate_fake_branch()
    await generate_fake_room()
    await generate_fake_course()

    await generate_fake_students()
    await generate_fake_groups()
    await generate_fake_student_groups()

    await generate_fake_hr_data()
    await generate_fake_marketing_data()
    await generate_fake_finance_data()
    await generate_fake_payment_data()

    # await generate_fake_lessons()
     
    print("\n\nFake data generated successfully!\n\n")
    

if __name__ == "__main__":
    asyncio.run(main())

