import asyncio

from fake_data.hr import generate_fake_hr_data
from fake_data.marketing import generate_fake_marketing_data
from fake_data.finance import generate_fake_finance_data

from .base_data import (
    generate_fake_centre,
    generate_fake_branch,
    generate_fake_room,
    generate_fake_course
)

from .students import generate_fake_students
from .users import generate_fake_users
from fake_data.groups import generate_fake_groups
from .studentgroups import generate_fake_student_groups


async def main():

    print("\n\nGenerating fake data...\n\n")
    # await generate_fake_centre()
    # await generate_fake_users()

    # await generate_fake_branch()

    # await generate_fake_room()
    # await generate_fake_course()
    # await generate_fake_students()
    # await generate_fake_groups()
    # await generate_fake_student_groups()

    # await generate_fake_hr_data()

    # await generate_fake_marketing_data()

    await generate_fake_finance_data()
     
    print("\n\nFake data generated successfully!\n\n")
    

if __name__ == "__main__":
    asyncio.run(main())

