"""Settings, read from the environment once at start-up."""

from __future__ import annotations

import os

_DEFAULTS = {
    "DEPOT_COUNTRY": "DE",
    "COURIER_TIMEOUT_S": "10",
    "SMS_SENDER": "DEPOT",
}
_VALUES = {key: os.environ.get(key, default) for key, default in _DEFAULTS.items()}


def setting(name: str) -> str:
    return _VALUES[name]
