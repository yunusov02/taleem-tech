"""A month of calls: parents, people who ask about courses, and some that were missed."""

import random
import uuid
from datetime import timedelta
from secrets import token_urlsafe

from sqlmodel import select

from apps import clock
from apps.auth.models import Membership
from apps.auth.tenancy import Tenant
from apps.calls.models import PhoneCall, PhoneLine
from apps.marketing.models import Lead
from apps.student.models import Guardian, Student, StudentGuardian
from apps.types import CallDirection, CallState, StudentStatus

CALLS = 90
NOTES = (
    "Ertaga to'lov qiladi",
    "Bola kasal, hafta oxirigacha kelmaydi",
    "Shanba kuni sinov darsiga keladi",
    "Narxini so'radi, maslahatlashib aytadi",
    "Ertalabki guruh kerak ekan",
)


async def connect_telephone(tenant: Tenant, staff: dict[str, uuid.UUID]) -> None:
    """`staff`: an inner number and whose it is. The line itself answers nobody."""
    session = tenant.session
    session.add(
        PhoneLine(
            domain="pbx00000.onpbx.ru",
            secret="not-a-real-key",
            hook_key=token_urlsafe(32),
        )
    )
    for extension, membership_id in staff.items():
        member = await session.get_one(Membership, membership_id)
        member.extension = extension

    parents = (
        select(Guardian.phone_number, Student.branch_id)
        .join(StudentGuardian, StudentGuardian.guardian_id == Guardian.id)
        .join(Student, Student.id == StudentGuardian.student_id)
        .where(Student.status == StudentStatus.ACTIVE)
        .order_by(Student.code)
    )
    asking = select(Lead.phone_number, Lead.branch_id).order_by(Lead.created_at)
    people = [
        *(await session.exec(parents.limit(40))).all(),
        *(await session.exec(asking.limit(40))).all(),
    ]
    members = list(staff.values())
    now = clock.now()
    waiting: set[str] = set()
    for minutes in sorted((random.randint(20, 43_200) for _ in range(CALLS))):
        began = now - timedelta(minutes=minutes)
        if not 9 <= clock.local_time(began).hour < 20:
            began -= timedelta(hours=11)
        number, branch_id = random.choice(people)
        is_in = random.random() < 0.65
        has_talked = random.random() < 0.8
        seconds = random.randint(25, 420) if has_talked else 0
        # Those who called in the last days and whom nobody has called back.
        is_waiting = (
            is_in and not has_talked and minutes < 4_000 and number not in waiting
        )
        if is_waiting:
            waiting.add(number)
        session.add(
            PhoneCall(
                external_id=str(uuid.uuid4()),
                direction=CallDirection.IN if is_in else CallDirection.OUT,
                state=CallState.DONE if has_talked else CallState.MISSED,
                phone_number=number,
                branch_id=branch_id,
                membership_id=(
                    random.choice(members) if has_talked or not is_in else None
                ),
                started_at=began,
                answered_at=began + timedelta(seconds=12) if has_talked else None,
                ended_at=began + timedelta(seconds=12 + seconds),
                talk_seconds=seconds,
                is_recorded=has_talked,
                needs_call_back=is_waiting,
                note=(
                    random.choice(NOTES)
                    if has_talked and random.random() < 0.4
                    else None
                ),
            )
        )
    await session.commit()
