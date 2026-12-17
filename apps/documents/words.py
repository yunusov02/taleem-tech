"""The fixed words of printed papers. The contract is written by the centre itself."""

from typing import Literal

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
    "page": ("{page}-bet", "стр. {page}"),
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


def say_month(day, language: Language) -> str:
    return f"{_MONTHS[language][day.month - 1]} {day.year}"
