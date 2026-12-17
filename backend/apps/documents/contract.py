"""The contract with a student: the text of the centre, filled in and numbered."""

import uuid
from typing import Any

from sqlalchemy.orm import joinedload, selectinload
from sqlmodel import func, select

from apps.auth.models import Membership
from apps.auth.tenancy import Tenant
from apps.centre.service import get_settings
from apps.crud import one_at_a_time, save
from apps.documents.models import Contract, ContractTemplate
from apps.documents.paper import Paper, money
from apps.enrollment.models import Enrollment
from apps.errors import ApiError, ErrorCode
from apps.group.models import Group, GroupTeacher
from apps.messaging.templates import PLACE, say_day
from apps.payments.billing import price_of
from apps.student.models import Student, StudentGuardian
from apps.types import PriceType, Weekday

WEEKDAYS = dict(
    zip(
        Weekday,
        (
            "dushanba",
            "seshanba",
            "chorshanba",
            "payshanba",
            "juma",
            "shanba",
            "yakshanba",
        ),
        strict=True,
    )
)
PRICES = {
    PriceType.FREE: "bepul",
    PriceType.MONTHLY: "{amount} so'm oyiga",
    PriceType.COURSE: "{amount} so'm butun kurs uchun",
    PriceType.LESSON: "{amount} so'm har bir dars uchun",
}

USUAL = """\
# O'quv xizmatlarini ko'rsatish shartnomasi № {number}

{day}

**{centre}** (keyingi o'rinlarda "Markaz") va **{guardian}** (keyingi o'rinlarda \
"Buyurtmachi") o'quvchi **{student}** manfaatlarini ko'zlab ushbu shartnomani tuzdilar.

## 1. Shartnoma mavzusi

1.1. Markaz o'quvchini "{course}" kursi bo'yicha {group} guruhida o'qitadi, \
Buyurtmachi esa o'qish haqini to'laydi.
1.2. Darslar {starts_on} dan boshlanadi. Dars jadvali: {schedule}.
1.3. Markaz jadval yoki o'qituvchi o'zgarsa, Buyurtmachini oldindan xabardor qiladi.

## 2. To'lov tartibi

2.1. O'qish narxi: **{price}**.
2.2. To'lov har oyning {due_day}-kunigacha naqd, plastik karta yoki onlayn to'lanadi.
2.3. Markaz aybi bilan o'tilmagan darslar uchun haq olinmaydi yoki ular boshqa kunda \
o'tib beriladi.

## 3. Tomonlarning majburiyatlari

3.1. Markaz malakali o'qituvchi, jihozlangan xona va o'quv dasturini ta'minlaydi, \
davomat va natijalar haqida ma'lumot beradi.
3.2. Buyurtmachi to'lovni o'z vaqtida amalga oshiradi va o'quvchi kela olmasa, oldindan \
xabar beradi.
3.3. O'quvchi ichki tartib qoidalariga rioya qiladi.

## 4. Muddat va bekor qilish

4.1. Shartnoma imzolangan kundan kuchga kiradi va o'qish tugaguncha amal qiladi.
4.2. Har bir tomon shartnomani ikkinchi tomonni ogohlantirib bekor qilishi mumkin. \
O'tilmagan darslar uchun oldindan to'langan pul qaytariladi.
4.3. Nizolar muzokara yo'li bilan, kelishilmasa, qonunda belgilangan tartibda hal \
qilinadi.

## 5. Tomonlar

**Markaz:** {centre}, telefon {centre_phone}
**Buyurtmachi:** {guardian}, telefon {guardian_phone}
**O'quvchi:** {student}, tug'ilgan kuni {birthday}, manzili {address}
"""
BLANK = "____________________"  # filled in with a pen
# To see the template with before there is anybody to make a contract with.
EXAMPLE = {
    "number": "1",
    "day": "1-sentabr 2026-yil",
    "student": "Ali Valiyev",
    "student_phone": "+998901112233",
    "birthday": "12.05.2014",
    "address": "Toshkent, Chilonzor 5",
    "guardian": "Vali Valiyev",
    "guardian_phone": "+998901112244",
    "course": "Ingliz tili",
    "group": "Ingliz tili 1",
    "teacher": "Olim Karimov",
    "schedule": "dushanba, chorshanba, juma 09:00–10:30",
    "price": "600 000 so'm oyiga",
    "starts_on": "01.09.2026",
    "due_day": "5",
}
WORDS = sorted([*EXAMPLE, "centre", "centre_phone"])


async def _get_template(tenant: Tenant) -> ContractTemplate | None:
    return (await tenant.session.exec(select(ContractTemplate))).first()


async def describe_template(tenant: Tenant) -> dict[str, Any]:
    template = await _get_template(tenant)
    return {
        "text": template.text if template else USUAL,
        "usual_text": USUAL,
        "words": WORDS,
    }


def _check_words(text: str) -> None:
    if unknown := sorted(set(PLACE.findall(text)) - set(WORDS)):
        words = ", ".join(f"{{{word}}}" for word in unknown)
        raise ApiError(ErrorCode.MESSAGE_UNKNOWN_WORDS, words=words)


async def change_template(tenant: Tenant, text: str) -> None:
    _check_words(text)
    await one_at_a_time(tenant.session, "contract-template")
    template = await _get_template(tenant) or ContractTemplate(text=text)
    template.text = text
    await save(tenant.session, template)


def _fill(text: str, values: dict[str, str | None]) -> str:
    return PLACE.sub(lambda place: values.get(place[1]) or BLANK, text)


def preview(tenant: Tenant, text: str) -> Paper:
    _check_words(text)
    centre = {"centre": tenant.centre.name, "centre_phone": tenant.centre.phone}
    return draw(_fill(text, {**EXAMPLE, **centre}))


def _say_schedule(group: Group) -> str:
    """ "dushanba, juma 09:00–10:30; shanba 14:00–15:30" """
    order = list(Weekday)
    hours: dict[tuple, list[Weekday]] = {}
    for row in group.times:
        hours.setdefault((row.start_time, row.end_time), []).append(row.weekday)
    return "; ".join(
        ", ".join(WEEKDAYS[day] for day in sorted(days, key=order.index))
        + f" {start:%H:%M}–{end:%H:%M}"
        for (start, end), days in sorted(hours.items())
    )


async def _facts(tenant: Tenant, contract: Contract) -> dict[str, str | None]:
    session = tenant.session
    place = await tenant.get(
        Enrollment,
        contract.enrollment_id,
        joinedload(Enrollment.student),
        joinedload(Enrollment.group).options(
            joinedload(Group.course),
            selectinload(Group.times),
            joinedload(Group.current_teacher)
            .joinedload(GroupTeacher.membership)
            .joinedload(Membership.user),
        ),
        fresh=True,
    )
    student: Student = place.student
    group: Group = place.group
    links = (
        select(StudentGuardian)
        .where(StudentGuardian.student_id == student.id)
        .options(joinedload(StudentGuardian.guardian))
        .order_by(StudentGuardian.is_primary.desc())
    )
    link = (await session.exec(links)).first()
    # A grown-up student signs for themselves.
    who = link.guardian if link else None
    rules = await get_settings(session)
    amount = money(price_of(place, group))
    signed_on = contract.signed_on
    return {
        "number": str(contract.number),
        "day": f"{say_day(signed_on)} {signed_on.year}-yil",
        "student": student.name,
        "student_phone": student.phone_number,
        "birthday": f"{student.birthday:%d.%m.%Y}" if student.birthday else None,
        "address": student.address,
        "guardian": who.full_name if who else student.name,
        "guardian_phone": who.phone_number if who else student.phone_number,
        "course": group.course.name,
        "group": group.name,
        "teacher": group.teacher.name if group.teacher else None,
        "schedule": _say_schedule(group),
        "price": PRICES[group.price_type].format(amount=amount),
        "starts_on": f"{place.joined_on:%d.%m.%Y}",
        "due_day": str(rules.payment_due_day),
        "centre": tenant.centre.name,
        "centre_phone": tenant.centre.phone,
    }


async def make_contract(tenant: Tenant, enrollment: Enrollment) -> Contract:
    session = tenant.session
    await one_at_a_time(session, "contract-number")
    # Numbers of deleted contracts are not given out again.
    last = select(func.max(Contract.number)).execution_options(include_deleted=True)
    contract = Contract(
        number=(await session.scalar(last) or 0) + 1,
        student_id=enrollment.student_id,
        enrollment_id=enrollment.id,
        created_by_id=tenant.id,
        text="",
    )
    template = (await describe_template(tenant))["text"]
    contract.text = _fill(template, await _facts(tenant, contract))
    await save(session, contract)
    return contract


async def get_contracts(tenant: Tenant, student_id: uuid.UUID) -> list[Contract]:
    statement = (
        tenant.select(Contract)
        .where(Contract.student_id == student_id)
        .order_by(Contract.number.desc())
    )
    return (await tenant.session.exec(statement)).all()


def draw(text: str) -> Paper:
    paper = Paper()
    paper.rich(text)
    paper.signatures(paper.say("centre"), paper.say("client"))
    return paper
