"""Prepares names and phone numbers for saving and searching."""

import re
import unicodedata

from anyascii import anyascii


def to_latin(name: str) -> str:
    """Lower case English letters, used only for search. Weak for Indian scripts: रमेश is "rmes"."""
    return " ".join(anyascii(name).lower().split())


def english_digits(text: str) -> str:
    """Turns digits of any script into 0 to 9, and leaves everything else as it is."""
    return "".join(
        str(unicodedata.digit(char)) if char.isdecimal() else char for char in text
    )


def clean_phone(text: str) -> str:
    """"+91 98000-01234" becomes "+919800001234". Raises ValueError if it is not a phone number."""
    phone = re.sub(r"[\s().\-\u2010-\u2015]", "", english_digits(text))
    if not re.fullmatch(r"\+?[0-9]{6,15}", phone):
        raise ValueError("not a phone number")
    return phone


def phone_digits_in(search: str) -> str:
    """The digits to search phone numbers for. Only the last ten, so that a number is found
    whether or not it was saved with its country code or a leading zero."""
    return re.sub(r"[^0-9]", "", english_digits(search))[-10:]
