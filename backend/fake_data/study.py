"""Grades, homework, exams and materials of the demo centres."""

import random
from decimal import Decimal

from sqlmodel import select

from apps import clock
from apps.auth.tenancy import Tenant
from apps.course.models import Course
from apps.crud import save
from apps.enrollment.models import Enrollment
from apps.group.models import Group
from apps.lessons.models import Lesson
from apps.lessons.schemas import TopicInput
from apps.lessons.service import set_topic
from apps.study import scores
from apps.study.certificates import issue
from apps.study.models import Material
from apps.study.schemas import (
    CertificateInput,
    ExamInput,
    HomeworkInput,
    HomeworkMarksInput,
    ResultsInput,
)
from apps.study.service import (
    check_homework,
    create_exam,
    get_exam,
    get_lesson_study,
    set_homework,
    set_results,
)
from apps.types import ExamKind

TOPICS = {
    "Ingliz tili": [
        "Present Simple", "Present Continuous", "Past Simple", "Irregular verbs",
        "Comparatives and superlatives", "Present Perfect", "Future forms",
        "Modal verbs", "First and second conditionals", "Passive voice",
        "Reported speech", "Articles and quantifiers", "Relative clauses",
        "Linking words in essays",
    ],
    "Matematika": [
        "Butun sonlar va kasrlar", "Nisbat va proporsiya", "Foizlar",
        "Chiziqli tenglamalar", "Tengsizliklar", "Kvadrat tenglamalar", "Funksiyalar",
        "Progressiyalar", "Uchburchaklar", "Aylana va doira", "Trigonometriya asoslari",
        "Ko'rsatkichli tenglamalar", "Ehtimollik", "Vektorlar",
    ],
    "IT asoslari": [
        "Kompyuter qurilmasi", "Fayllar va papkalar", "Word bilan ishlash",
        "Excelda jadval", "Excelda formulalar", "Taqdimot tayyorlash",
        "Internet va xavfsizlik", "HTML sahifa", "CSS bilan bezash",
        "Python: o'zgaruvchilar", "Python: shartlar", "Python: sikllar",
        "Python: funksiyalar", "Kichik loyiha",
    ],
}  # fmt: skip
LINKS = {
    "Ingliz tili": [
        ("Essential Grammar in Use", "https://example.com/grammar.pdf", True),
        ("Tinglash uchun audiolar", "https://example.com/audio", True),
        ("O'qituvchi kitobi", "https://example.com/teacher.pdf", False),
    ],
    "Matematika": [("Masalalar to'plami", "https://example.com/masalalar.pdf", True)],
    "IT asoslari": [("Dars slaydlari", "https://example.com/slaydlar", True)],
}
EXAMS = {
    "Ingliz tili": ("Mock IELTS", ExamKind.IELTS, None),
    "Matematika": ("DTM sinovi", ExamKind.DTM, None),
    "IT asoslari": ("Oylik nazorat", ExamKind.POINTS, Decimal(100)),
}
HOMEWORK = [
    "{n}-mashqni bajarish, {m} ta yangi so'z yodlash",
    "Darslik {n}-bet, barcha misollar",
    "Mavzu bo'yicha {m} ta gap yoki masala yozib kelish",
]
GRADES = {5: 35, 4: 40, 3: 20, 2: 5}
DONE = {"done": 70, "partly": 18, "missed": 12}


def _pick(weights: dict) -> object:
    return random.choices(list(weights), list(weights.values()))[0]


async def add_materials(tenant: Tenant, courses: list[Course]) -> None:
    for course in courses:
        for name, link, for_students in LINKS[course.name]:
            tenant.session.add(
                Material(
                    course_id=course.id, name=name, link=link, for_students=for_students
                )
            )
    await save(tenant.session)


def grade(status: str) -> int | None:
    """Two of three who were there are asked."""
    if status not in ("present", "late") or random.random() > 0.65:
        return None
    return _pick(GRADES)


async def study(tenant: Tenant, lesson: Lesson) -> None:
    """The topic, the homework of the last lesson and a new one."""
    plan = await get_lesson_study(tenant, lesson)
    # Some topics take two lessons.
    if plan["next_topic_id"] and random.random() < 0.4:
        await set_topic(tenant, lesson, TopicInput(topic_id=plan["next_topic_id"]))
    if plan["check"] and plan["check"]["rows"]:
        marks = [
            {"student_id": row["student"].id, "status": _pick(DONE)}
            for row in plan["check"]["rows"]
        ]
        await check_homework(tenant, lesson, HomeworkMarksInput(marks=marks))
    if random.random() < 0.7:
        text = random.choice(HOMEWORK)
        text = text.format(n=random.randint(3, 90), m=random.choice([5, 10, 15]))
        await set_homework(tenant, lesson, HomeworkInput(text=text))


def _parts(kind: ExamKind, highest: Decimal | None, skill: float) -> dict:
    parts = {}
    for part in scores.parts_of(kind, highest):
        share = min(1, max(0.1, random.gauss(skill, 0.1)))
        steps = int(float(part.highest) * share / float(max(part.step, Decimal("0.5"))))
        parts[part.name] = steps * max(part.step, Decimal("0.5"))
    return parts


async def examine(tenant: Tenant, group_id) -> None:
    group = await tenant.get(Group, group_id)
    course = await tenant.session.get_one(Course, group.course_id)
    name, kind, highest = EXAMS[course.name]
    exam = await create_exam(
        tenant,
        ExamInput(
            group_id=group.id,
            name=name,
            kind=kind,
            held_on=clock.today(),
            max_score=highest,
        ),
    )
    rows = [
        {
            "student_id": row["student"].id,
            "parts": _parts(kind, highest, random.uniform(0.45, 0.9)),
        }
        for row in (await get_exam(tenant, exam.id))["rows"]
        if random.random() < 0.9
    ]
    if rows:
        await set_results(tenant, exam, ResultsInput(results=rows))


async def give_certificates(tenant: Tenant, group_id) -> None:
    statement = select(Enrollment.student_id).where(Enrollment.group_id == group_id)
    for student_id in (await tenant.session.exec(statement.limit(2))).all():
        data = CertificateInput(
            student_id=student_id, group_id=group_id, result=random.choice(["B1", "B2"])
        )
        await issue(tenant, data)
