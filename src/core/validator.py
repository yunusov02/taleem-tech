from collections.abc import Sequence
from dataclasses import dataclass
from typing import Optional

import phonenumbers


@dataclass
class PhoneNumberValidator:

    default_region: Optional[str] = "UZ"
    number_format: str = "E164"
    supported_regions: Optional[Sequence[str]] = ("UZ",)


def uz_phone_validator(v: str) -> str:
    num = phonenumbers.parse(v, "UZ")
    if not phonenumbers.is_valid_number(num):
        raise ValueError("Invalid Uzbekistan phone number")
    return phonenumbers.format_number(num, phonenumbers.PhoneNumberFormat.E164)
