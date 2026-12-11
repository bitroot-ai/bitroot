"""Numbered schema migrations, applied in order by `python -m boxoffice.migrations`."""

import importlib
import pkgutil

from .. import db


def apply_all() -> None:
    done = {r["name"] for r in db.fetch("SELECT name FROM migrations")}
    for info in sorted(pkgutil.iter_modules(__path__), key=lambda m: m.name):
        if info.name not in done:
            importlib.import_module(f"{__name__}.{info.name}").up()
            db.execute("INSERT INTO migrations (name) VALUES (?)", info.name)
