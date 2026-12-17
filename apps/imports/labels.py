"""Words for the cells that have a fixed list. The same as in the interface."""

from apps.types import Gender, GuardianRelation, LeadSource, PaymentMethod

YES = {"uz": "Ha", "ru": "Да"}
NO = {"uz": "Yo'q", "ru": "Нет"}

GENDERS = {
    Gender.FEMALE: {"uz": "Ayol", "ru": "Женский"},
    Gender.MALE: {"uz": "Erkak", "ru": "Мужской"},
}
RELATIONS = {
    GuardianRelation.MOTHER: {"uz": "Onasi", "ru": "Мать"},
    GuardianRelation.FATHER: {"uz": "Otasi", "ru": "Отец"},
    GuardianRelation.OTHER: {"uz": "Boshqa", "ru": "Другое"},
}
METHODS = {
    PaymentMethod.CASH: {"uz": "Naqd", "ru": "Наличные"},
    PaymentMethod.TERMINAL: {"uz": "Terminal", "ru": "Терминал"},
    PaymentMethod.TRANSFER: {"uz": "O'tkazma", "ru": "Перевод"},
    PaymentMethod.PAYME: {"uz": "Payme", "ru": "Payme"},
    PaymentMethod.CLICK: {"uz": "Click", "ru": "Click"},
    PaymentMethod.UZUM: {"uz": "Uzum", "ru": "Uzum"},
}
SOURCES = {
    LeadSource.INSTAGRAM: {"uz": "Instagram", "ru": "Instagram"},
    LeadSource.FACEBOOK: {"uz": "Facebook", "ru": "Facebook"},
    LeadSource.WEBSITE: {"uz": "Sayt", "ru": "Сайт"},
    LeadSource.REFERRAL: {"uz": "Tanish orqali", "ru": "По рекомендации"},
    LeadSource.WALK_IN: {"uz": "O'zi kelgan", "ru": "Пришёл сам"},
    LeadSource.PHONE_CALL: {"uz": "Qo'ng'iroq", "ru": "Звонок"},
    LeadSource.TELEGRAM: {"uz": "Telegram", "ru": "Telegram"},
    LeadSource.EVENT: {"uz": "Tadbir", "ru": "Мероприятие"},
}
