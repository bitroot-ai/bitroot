"""Configuration values, from the deployment's config file."""

from __future__ import annotations

import json
from pathlib import Path

_VALUES: dict[str, str] = {}


def load(path: Path) -> None:
    _VALUES.update(json.loads(path.read_text()))


def value(key: str) -> str:
    if key not in _VALUES:
        raise KeyError(f"config key {key} is not set")
    return _VALUES[key]
