from random import choice

from faker import Faker


def _fake_uzb_phone(faker: Faker) -> str:
    # Uzbekistan format: +998 (XX) XXX-XX-XX
    operator_codes = ["90", "91", "93", "94", "95", "97", "98", "99", "33", "88"]
    operator = choice(operator_codes)
    number = f"+998{operator}{faker.random_number(digits=7, fix_len=True)}"
    return number
