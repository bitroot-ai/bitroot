"""Phone numbers."""

from __future__ import annotations

import re


def normalise(raw: str, default_country: str = "+44") -> str:
    digits = re.sub(r"[^\d+]", "", raw)
    if digits.startswith("00"):
        digits = "+" + digits[2:]
    if digits.startswith("0"):
        digits = default_country + digits[1:]
    if not re.fullmatch(r"\+\d{8,15}", digits):
        raise ValueError("not a phone number")
    return digits
