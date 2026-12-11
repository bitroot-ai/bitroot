"""Validators for anything a customer types on the website."""

import re

POSTCODE = re.compile(r"^[A-Z]{1,2}[0-9][0-9A-Z]? ?[0-9][A-Z]{2}$")


class FormError(ValueError):
    pass


def clean_text(value: str, max_len: int = 200) -> str:
    value = value.strip()
    if not value or len(value) > max_len:
        raise FormError("invalid text")
    return value
