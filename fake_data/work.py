"""Hiring, papers, leave and visits to lessons of the demo centre."""

import random
import uuid
from datetime import timedelta

from sqlmodel import select

from apps import clock
from apps.auth.tenancy import Tenant
from apps.hiring.models import Vacancy
from apps.hiring.schemas import CandidateInput, VacancyInput
from apps.hiring.service import create_candidate, create_vacancy
from apps.lessons.models import Lesson
from apps.types import LeaveKind, LessonStatus
from apps.work.kpi import set_goals
from apps.work.schemas import DocumentInput, LeaveFields, ObservationInput
from apps.work.service import (
    ask_for_leave,
    create_document,
    create_observation,
)

VACANCIES = {
    "Ingliz tili o'qituvchisi": (
        "5–8 mln so'm",
        "IELTS 7.0 yoki undan yuqori.\nKamida 1 yil tajriba.\n"
        "Haftasiga 5 kun, kuniga 4–6 soat dars.",
    ),
    "Administrator": (
        "3–4 mln so'm",
        "O'zbek va rus tillarida ravon gaplashish.\nSmena: 9:00–18:00.",
    ),
}
CANDIDATES = (
    ("Nodira Yo'ldosheva", "new", "IELTS 7.5. Uch yil maktabda ishlaganman."),
    ("Jahongir Saidov", "new", "Universitetning 4-kursida o'qiyman, IELTS 7.0."),
    ("Malika Usmonova", "interview", "CELTA sertifikatim bor."),
    ("Bekzod Olimov", "trial", "5 yil repetitorlik tajribasi."),
    ("Shahnoza Karimova", "rejected", None),
)
PAPERS = (("Diplom", None), ("Mehnat shartnomasi", 200), ("Tibbiy daftarcha", 9))
GOALS = {
    "lessons": 12,
    "attendance": 85,
    "kept": 95,
    "exams": 70,
    "homework": 80,
    "prompt": 95,
    "observation": 4,
    "leads_won": 20,
    "tasks_done": 90,
}
GOOD = (
    "Darsni qiziqarli boshladi, hamma jalb bo'ldi.",
    "Yangi mavzuni oddiy misollar bilan tushuntirdi.",
)
ADVICE = (
    "Orqada o'tirgan o'quvchilardan ham tez-tez so'rang.",
    "Dars oxirida 5 daqiqa takrorlashga qoldiring.",
)


async def hire(tenant: Tenant) -> None:
    for title, (pay, description) in VACANCIES.items():
        data = VacancyInput(title=title, pay=pay, description=description)
        await create_vacancy(tenant, data)
    vacancy = (await tenant.session.exec(select(Vacancy).limit(1))).one()
    for number, (name, stage, about) in enumerate(CANDIDATES):
        meets = clock.now() + timedelta(days=2) if stage == "interview" else None
        data = CandidateInput(
            name=name,
            phone_number=f"+99890888000{number}",
            vacancy_id=vacancy.id,
            about=about,
            stage=stage,
            meeting_at=meets,
        )
        await create_candidate(tenant, data)


async def look_after_staff(tenant: Tenant, teachers: list[uuid.UUID]) -> None:
    today = clock.today()
    for number, teacher in enumerate(teachers):
        for name, days in PAPERS:
            ends = days and today + timedelta(days=days * (number + 1))
            paper = DocumentInput(staff_id=teacher, name=name, expires_on=ends)
            await create_document(tenant, paper)
    asks, rests = teachers[:2]
    start = today + timedelta(days=4)
    await ask_for_leave(
        tenant,
        asks,
        LeaveFields(
            kind=LeaveKind.VACATION,
            starts_on=start,
            ends_on=start + timedelta(days=4),
            reason="Oilaviy to'y",
        ),
        is_approved=False,
    )
    ill = LeaveFields(
        kind=LeaveKind.SICK, starts_on=today, ends_on=today + timedelta(days=1)
    )
    await ask_for_leave(tenant, rests, ill, is_approved=True)
    await set_goals(tenant, GOALS)


async def visit_lessons(tenant: Tenant, teachers: list[uuid.UUID]) -> None:
    for teacher in teachers:
        statement = (
            select(Lesson)
            .where(Lesson.teacher_id == teacher, Lesson.status == LessonStatus.HELD)
            .order_by(Lesson.starts_at.desc())
            .limit(2)
        )
        for lesson in (await tenant.session.exec(statement)).all():
            parts = (
                "preparation",
                "explanation",
                "engagement",
                "atmosphere",
                "timing",
                "result",
            )
            visit = ObservationInput(
                lesson_id=lesson.id,
                scores={part: random.choice([3, 4, 4, 5, 5]) for part in parts},
                good=random.choice(GOOD),
                advice=random.choice(ADVICE),
            )
            await create_observation(tenant, visit)
