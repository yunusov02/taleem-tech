import phonenumbers


def phone_validator(value: str) -> str:
    """Any spelling of a phone number -> E164. Without a country code: Uzbekistan."""
    try:
        number = phonenumbers.parse(value, "UZ")
    except phonenumbers.NumberParseException:
        number = None
    if number is None or not phonenumbers.is_valid_number(number):
        raise ValueError("Not a valid phone number")
    return phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)
