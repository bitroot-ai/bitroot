"""Shop settings, read once from settings.toml at start-up."""

import tomllib
from pathlib import Path

SETTINGS_FILE = Path(__file__).with_name("settings.toml")


def load() -> dict:
    return tomllib.loads(SETTINGS_FILE.read_text())


def shop_setting(name: str, default=None):
    return load().get("shop", {}).get(name, default)
