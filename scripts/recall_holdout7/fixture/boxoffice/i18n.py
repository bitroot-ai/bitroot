"""Customer-facing text in the customer's language."""

import json
from pathlib import Path

LOCALES = Path(__file__).parent.parent / "locales"
_cache: dict[str, dict[str, str]] = {}


def _strings(lang: str) -> dict[str, str]:
    if lang not in _cache:
        path = LOCALES / f"{lang}.json"
        _cache[lang] = json.loads(path.read_text()) if path.exists() else {}
    return _cache[lang]


def t(key: str, lang: str = "en", **values: str) -> str:
    text = _strings(lang).get(key) or _strings("en")[key]
    return text.format(**values)


def languages() -> list[str]:
    return sorted(p.stem for p in LOCALES.glob("*.json"))
