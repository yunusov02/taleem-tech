import asyncio

from .apps_data.admin_user import generate_fake_admin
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
    
    await generate_fake_admin()
    print("✅ Admin user created.")

    await generate_fake_centre()
    print("✅ Centres created.")

    await generate_fake_users()
    print("✅ Users created.")

    await generate_fake_branch()
    print("✅ Branches created.")

    await generate_fake_room()
    print("✅ Rooms created.")

    await generate_fake_course()
    print("✅ Courses created.")

    await generate_fake_students()
    print("✅ Students created.")

    await generate_fake_groups()
    print("✅ Groups created.")

    await generate_fake_student_groups()
    print("✅ Student Groups created.")

    await generate_fake_hr_data()
    print("✅ HR Data created.")

    await generate_fake_marketing_data()
    print("✅ Marketing Data created.")

    await generate_fake_finance_data()
    print("✅ Finance Data created.")

    await generate_fake_payment_data()
    print("✅ Payment Data created.")
    # await generate_fake_lessons()
     
    print("\n\nFake data generated successfully!\n\n")
    

if __name__ == "__main__":
    asyncio.run(main())

