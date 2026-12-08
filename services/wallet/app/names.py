"""Checks on names, phone numbers and ID numbers."""

import re

_NATIONAL_ID = re.compile(r"^(\d{2})(\d{6,7})([A-Z])(\d{2})$")
_CHECK_LETTERS = "ZABCDEFGHJKLMNPQRSTVWXY"


def normalise_phone(text: str) -> str:
    """'0771 234 567' and '+263 77 123 4567' are both +263771234567."""
    digits = re.sub(r"[\s()\-]", "", text)
    if digits.startswith("00"):
        digits = "+" + digits[2:]
    elif digits.startswith("0"):
        digits = "+263" + digits[1:]
    elif not digits.startswith("+"):
        digits = "+" + digits
    if not re.fullmatch(r"\+[0-9]{8,15}", digits):
        raise ValueError("is not a phone number")
    return digits


def same_person(a: str, b: str) -> bool:
    """
    Could these two names be the same person? Order, capitals and extra middle names do not matter:
    'Chipo Moyo' = 'MOYO CHIPO GRACE'. Every word of the shorter name must be in the longer one.
    """
    one, two = (set(re.findall(r"[^\W\d_]+", name.lower())) for name in (a, b))
    shorter, longer = sorted((one, two), key=len)
    return len(shorter) >= 2 and shorter <= longer


def clean_id_number(kind: str, text: str) -> str:
    """The number in one standard form. Raises ValueError if it cannot be right."""
    number = re.sub(r"[^A-Z0-9]", "", text.upper())
    if kind == "NATIONAL_ID":
        match = _NATIONAL_ID.match(number)
        if not match:
            raise ValueError("is not a Zimbabwean ID number, such as 63-123456 B 42")
        # The letter follows from the digits before it, so a typing mistake shows.
        if _CHECK_LETTERS[int(match[1] + match[2]) % 23] != match[3]:
            raise ValueError("has a mistake in it: the letter does not fit the digits")
    elif not 5 <= len(number) <= 20:
        raise ValueError("must be 5 to 20 letters and digits")
    return number
