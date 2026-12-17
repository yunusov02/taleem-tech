"""Where the families of the demo centre live: more of them near their branch."""

import random
from collections.abc import Sequence

from sqlmodel import select

from apps.auth.tenancy import Tenant
from apps.branch.models import Branch
from apps.homes.models import StudentHome
from apps.student.models import Guardian, Student, StudentGuardian
from apps.types import AgreedAs, StudentStatus

# The middle of Tashkent and of Chilonzor.
PLACES = ((41.3111, 69.2797), (41.2756, 69.2036))
ADDRESSES = ("Amir Temur shoh ko'chasi, 15-uy", "Chilonzor, 5-mavze, 12-uy")
AGREE = 0.6


def put_on_the_map(branches: Sequence[Branch]) -> None:
    for branch, (latitude, longitude), address in zip(
        branches, PLACES, ADDRESSES, strict=True
    ):
        branch.location = address
        branch.latitude, branch.longitude = latitude, longitude


async def send_homes(tenant: Tenant, branches: Sequence[Branch]) -> None:
    places = {branch.id: branch for branch in branches}
    statement = (
        select(Student, Guardian)
        .join(StudentGuardian, StudentGuardian.student_id == Student.id)
        .join(Guardian, Guardian.id == StudentGuardian.guardian_id)
        .where(Student.status == StudentStatus.ACTIVE, StudentGuardian.is_primary)
        .order_by(Student.code)
    )
    for student, guardian in (await tenant.session.exec(statement)).all():
        if random.random() > AGREE:
            continue
        near = places[student.branch_id]
        if random.random() < 0.1:  # they do not know about the other branch
            near = next(row for row in branches if row is not near)
        far = 0.05 if random.random() < 0.15 else 0.016  # degrees
        is_from_telegram = random.random() < 0.7
        home = StudentHome(
            student_id=student.id,
            latitude=round(random.gauss(near.latitude, far), 5),
            longitude=round(random.gauss(near.longitude, far * 1.3), 5),
            agreed_by=guardian.full_name,
            agreed_as=AgreedAs.GUARDIAN,
            created_by_id=None if is_from_telegram else tenant.id,
        )
        tenant.session.add(home)
    await tenant.session.commit()
