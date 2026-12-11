"""Configuration, read once at start-up from the environment and the clinic file."""

from __future__ import annotations

import os

_DEFAULTS = {"SMS_SENDER": "clinicbook", "REMINDER_HOURS": "24"}
_VALUES: dict[str, str] = {}


def load() -> None:
    _VALUES.clear()
    _VALUES.update({**_DEFAULTS, **{k: v for k, v in os.environ.items() if k.isupper()}})


def get(name: str, default: str | None = None) -> str:
    if not _VALUES:
        load()
    value = _VALUES.get(name, default)
    if value is None:
        raise KeyError(f"missing setting {name}")
    return value
