"""The fixed words of printed papers. The contract is written by the centre itself."""

from enum import Enum
from typing import Literal

from apps.types import CashCategory, LeadSource, PaymentKind, StudentStatus

Language = Literal["uz", "ru"]

_WORDS = {
    "receipt": ("To'lov cheki", "Квитанция об оплате"),
    "refund": ("Pul qaytarish cheki", "Квитанция о возврате"),
    "cancelled": ("BEKOR QILINGAN", "ОТМЕНЕНА"),
    "day": ("Sana", "Дата"),
    "student": ("O'quvchi", "Ученик"),
    "code": ("Kodi", "Код"),
    "groups": ("Guruhi", "Группа"),
    "method": ("To'lov turi", "Способ оплаты"),
    "cashier": ("Qabul qildi", "Принял(а)"),
    "comment": ("Izoh", "Комментарий"),
    "balance": ("Hisobi ({day})", "Баланс ({day})"),
    "not_fiscal": ("Fiskal chek emas", "Не является фискальным чеком"),
    "fiscal": ("Fiskal chek", "Фискальный чек"),
    "cash": ("Naqd", "Наличные"),
    "terminal": ("Terminal", "Терминал"),
    "transfer": ("O'tkazma", "Перевод"),
    "payme": ("Payme", "Payme"),
    "click": ("Click", "Click"),
    "uzum": ("Uzum", "Uzum"),
    "payroll": ("Ish haqi vedomosti", "Ведомость заработной платы"),
    "staff": ("Xodim", "Сотрудник"),
    "earned": ("Hisoblandi", "Начислено"),
    "bonus": ("Bonus", "Бонус"),
    "penalty": ("Jarima", "Штраф"),
    "advance": ("Avans", "Аванс"),
    "to_pay": ("Beriladi", "К выдаче"),
    "signature": ("Imzo", "Подпись"),
    "total": ("Jami", "Итого"),
    "director": ("Direktor", "Директор"),
    "accountant": ("Buxgalter", "Бухгалтер"),
    "draft": ("Tasdiqlanmagan qatorlar bor", "Есть неутверждённые строки"),
    "sum": ("so'm", "сум"),
    "centre": ("Markaz", "Учебный центр"),
    "client": ("O'quvchi yoki ota-onasi", "Ученик или родитель"),
    "certificate": ("SERTIFIKAT", "СЕРТИФИКАТ"),
    "certificate_given": ("Ushbu sertifikat egasi", "Настоящим подтверждается, что"),
    "certificate_for": (
        "“{course}” kursini muvaffaqiyatli tamomladi",
        "успешно завершил(а) курс «{course}»",
    ),
    "certificate_result": ("Natijasi: {result}", "Результат: {result}"),
    "certificate_check": ("Haqiqiyligini tekshirish", "Проверка подлинности"),
    "progress": ("O'qish natijalari", "Результаты обучения"),
    "lessons": ("Belgilangan darslar", "Отмеченные занятия"),
    "present": ("Keldi", "Присутствовал(а)"),
    "late": ("Kechikdi", "Опоздал(а)"),
    "absent": ("Kelmadi", "Отсутствовал(а)"),
    "excused": ("Sababli", "По уважительной причине"),
    "grade": ("O'rtacha baho", "Средняя оценка"),
    "homework": ("Uy vazifasi", "Домашние задания"),
    "homework_counts": (
        "{done} ta bajarilgan, {partly} ta qisman, {missed} ta bajarilmagan",
        "выполнено: {done}, частично: {partly}, не выполнено: {missed}",
    ),
    "topics": ("O'tilgan mavzular", "Пройденные темы"),
    "exams": ("Imtihonlar", "Экзамены"),
    "exam": ("Imtihon", "Экзамен"),
    "parts": ("Qismlari", "Части"),
    "score": ("Ball", "Балл"),
    "level": ("Daraja", "Уровень"),
    "nothing": (
        "Bu davrda belgilangan darslar va imtihonlar yo'q.",
        "За этот период нет отмеченных занятий и экзаменов.",
    ),
    "listening": ("Tinglash", "Аудирование"),
    "reading": ("O'qish", "Чтение"),
    "writing": ("Yozish", "Письмо"),
    "speaking": ("Gapirish", "Говорение"),
    "language": ("Ona tili", "Родной язык"),
    "maths": ("Matematika", "Математика"),
    "history": ("Tarix", "История"),
    "first": ("1-fan", "1-й предмет"),
    "second": ("2-fan", "2-й предмет"),
    "page": ("{page}-bet", "стр. {page}"),
    "list_students": ("O'quvchilar", "Ученики"),
    "list_debtors": ("Qarzdorlar", "Должники"),
    "list_payments": ("To'lovlar", "Платежи"),
    "list_attendance": ("Davomat", "Посещаемость"),
    "list_leads": ("Lidlar", "Лиды"),
    "list_cash": ("Kassa", "Касса"),
    "list_groups": ("Guruhlar foydasi", "Прибыль групп"),
    "month_report": ("Oylik hisobot", "Отчёт за месяц"),
    "branch": ("Filial", "Филиал"),
    "until_day": ("{day} holatiga", "По состоянию на {day}"),
    "money": ("Pul", "Деньги"),
    "article": ("Modda", "Статья"),
    "this_month": ("Shu oy", "Этот месяц"),
    "last_month": ("O'tgan oy", "Прошлый месяц"),
    "plan": ("Reja", "План"),
    "income": ("Daromad", "Доход"),
    "expense": ("Xarajat", "Расход"),
    "profit": ("Foyda", "Прибыль"),
    "lessons_money": ("Darslar puli", "Стоимость занятий"),
    "received": ("Kassaga tushgan to'lovlar", "Поступившие платежи"),
    "people": ("O'quvchilar", "Ученики"),
    "studying": ("Oy oxirida o'qiyotganlar", "Учились в конце месяца"),
    "came": ("Yangi kelganlar", "Пришли"),
    "left": ("Ketganlar", "Ушли"),
    "attendance": ("Davomat", "Посещаемость"),
    "debt": ("Qarz (bugun)", "Долги (сегодня)"),
    "advertising": ("Reklama", "Реклама"),
    "source": ("Qayerdan", "Источник"),
    "leads": ("Lidlar", "Лиды"),
    "trials": ("Sinov darsi", "Пробный урок"),
    "became": ("O'quvchi bo'ldi", "Стали учениками"),
    "paid": ("To'ladi", "Заплатили"),
    "group_profits": ("Guruhlar", "Группы"),
    "teacher": ("O'qituvchi", "Преподаватель"),
}
# The same words as in the interface.
_VALUES: dict[Enum, tuple[str, str]] = {
    CashCategory.STUDENT_PAYMENT: ("O'quvchi to'lovi", "Оплата ученика"),
    CashCategory.SALARY: ("Ish haqi", "Зарплата"),
    CashCategory.OTHER_INCOME: ("Boshqa daromad", "Другой доход"),
    CashCategory.RENT: ("Ijara", "Аренда"),
    CashCategory.TAX: ("Soliq", "Налоги"),
    CashCategory.INTERNET: ("Internet", "Интернет"),
    CashCategory.ELECTRICITY: ("Elektr", "Электричество"),
    CashCategory.UTILITY: ("Kommunal", "Коммунальные"),
    CashCategory.PHONE: ("Telefon aloqasi", "Телефонная связь"),
    CashCategory.INSURANCE: ("Sug'urta", "Страховка"),
    CashCategory.MAINTENANCE: ("Ta'mirlash", "Ремонт"),
    CashCategory.SECURITY: ("Qo'riqlash", "Охрана"),
    CashCategory.CLEANING: ("Tozalash", "Уборка"),
    CashCategory.AMORTIZATION: ("Amortizatsiya", "Амортизация"),
    CashCategory.SOFTWARE: ("Dasturlar", "Программы"),
    CashCategory.MARKETING: ("Reklama", "Реклама"),
    CashCategory.OTHER_EXPENSE: ("Boshqa xarajat", "Другой расход"),
    CashCategory.TRANSFER: ("Pul ko'chirish", "Перемещение"),
    CashCategory.OWNER_IN: ("Egasi qo'shgan pul", "Вложил владелец"),
    CashCategory.OWNER_OUT: ("Egasi olgan pul", "Забрал владелец"),
    LeadSource.INSTAGRAM: ("Instagram", "Instagram"),
    LeadSource.FACEBOOK: ("Facebook", "Facebook"),
    LeadSource.WEBSITE: ("Sayt", "Сайт"),
    LeadSource.REFERRAL: ("Tanish orqali", "По рекомендации"),
    LeadSource.WALK_IN: ("O'zi kelgan", "Пришёл сам"),
    LeadSource.PHONE_CALL: ("Qo'ng'iroq", "Звонок"),
    LeadSource.TELEGRAM: ("Telegram", "Telegram"),
    LeadSource.EVENT: ("Tadbir", "Мероприятие"),
    StudentStatus.ACTIVE: ("Faol", "Активный"),
    StudentStatus.FROZEN: ("Muzlatilgan", "Заморожен"),
    StudentStatus.GRADUATED: ("Bitirgan", "Выпускник"),
    StudentStatus.LEFT: ("Ketgan", "Ушёл"),
    PaymentKind.PAYMENT: ("To'lov", "Оплата"),
    PaymentKind.REFUND: ("Qaytarish", "Возврат"),
}
_MONTHS = {
    "uz": (
        "yanvar", "fevral", "mart", "aprel", "may", "iyun",
        "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr",
    ),
    "ru": (
        "январь", "февраль", "март", "апрель", "май", "июнь",
        "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь",
    ),
}  # fmt: skip


def say(word: str, language: Language, **values: object) -> str:
    uzbek, russian = _WORDS[word]
    return (russian if language == "ru" else uzbek).format(**values)


def name_of(value: Enum, language: Language) -> str:
    """Payment methods are among the words above."""
    if value not in _VALUES:
        return say(value.value, language)
    uzbek, russian = _VALUES[value]
    return russian if language == "ru" else uzbek


def say_month(day, language: Language) -> str:
    return f"{_MONTHS[language][day.month - 1]} {day.year}"


def say_date(day, language: Language) -> str:
    if language == "ru":
        return f"{day:%d.%m.%Y}"
    return f"{day.year}-yil {day.day}-{_MONTHS[language][day.month - 1]}"
