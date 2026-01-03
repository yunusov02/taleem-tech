import random
import string


def student_unique_identifier_factory():
    return "".join(random.choices(string.ascii_uppercase, k=3)) + "".join(
        random.choices("0123456789", k=9)
    )


async def verify_student():
    pass
