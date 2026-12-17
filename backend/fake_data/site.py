"""The public page of the demo centre: http://localhost:5173/c/demo-akademiya"""

from sqlmodel import select

from apps.auth.tenancy import Tenant
from apps.course.models import Course
from apps.site.schemas import SiteInput
from apps.site.service import save_site, suggest_slug
from apps.types import SiteBlockKind as Kind

ABOUT = (
    "Guruhda 12 kishidan ko'p emas. Har oy sinov imtihoni bo'ladi, natijasini "
    "ota-ona Telegram'da ko'radi.\n\nBirinchi dars bepul: avval ko'rib, keyin qaror "
    "qiling."
)
LINES = {
    Kind.NUMBERS: [
        ("12", "guruhdagi eng ko'p o'quvchi"),
        ("3", "haftasiga dars"),
        ("1", "bepul sinov darsi"),
    ],
    Kind.TEACHERS: [
        ("Aziza Karimova", "Ingliz tili. IELTS 8.0, 7 yillik tajriba"),
        ("Bobur Aliyev", "Matematika. DTM tayyorlovi"),
        ("Malika Yusupova", "Rus tili, boshlang'ich sinflar"),
    ],
    Kind.REVIEWS: [
        (
            "Nilufar, ona",
            "Qizim har darsdan keyin nima o'tganini aytib beradi. Davomat va bahosi "
            "telefonimga keladi.",
        ),
        ("Sardor, 17 yosh", "Yarim yilda B1 dan B2 ga chiqdim."),
    ],
    Kind.QUESTIONS: [
        (
            "Kurs o'rtasida qo'shilsa bo'ladimi?",
            "Ha. Darajangizni aniqlab, mos guruhga qo'shamiz, to'lov qolgan darslar "
            "uchun hisoblanadi.",
        ),
        (
            "Darsga kelolmasam nima bo'ladi?",
            "Oldindan xabar bersangiz, boshqa guruhda o'tib olasiz.",
        ),
    ],
}
ORDER = (
    Kind.COURSES,
    Kind.ABOUT,
    Kind.NUMBERS,
    Kind.TEACHERS,
    Kind.REVIEWS,
    Kind.QUESTIONS,
    Kind.BRANCHES,
    Kind.FORM,
    Kind.RESULTS,
    Kind.GALLERY,
)


COURSES = {
    "Ingliz tili": ("A1 dan B2 gacha", 9, "So'zlashuv, grammatika va IELTS asoslari."),
    "Matematika": ("5–11-sinf", 8, "Maktab dasturi va DTM masalalari."),
    "IT asoslari": ("Boshlang'ich", 6, "Kompyuter, Scratch va Python."),
}


async def publish_site(tenant: Tenant) -> None:
    tenant.centre.phone = "+998712000000"
    for course in (await tenant.session.exec(select(Course))).all():
        level, months, text = COURSES[course.name]
        course.level, course.duration_months, course.description = level, months, text
    blocks = [
        {
            "kind": kind,
            "is_shown": kind not in (Kind.RESULTS, Kind.GALLERY),
            "text": ABOUT if kind is Kind.ABOUT else "",
            "items": [{"title": a, "text": b} for a, b in LINES.get(kind, ())],
        }
        for kind in ORDER
    ]
    page = SiteInput(
        slug=suggest_slug(tenant.centre.name),
        is_published=True,
        language="uz",
        colour="blue",
        headline="Ingliz tili, matematika va rus tili maktab bolalari uchun",
        intro="Toshkentda ikki filial. Darslar maktabdan keyin, haftasiga uch kun.",
        telegram="demo_akademiya",
        blocks=blocks,
    )
    await save_site(tenant, page)
