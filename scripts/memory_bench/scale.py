"""The "scale" variant of the memory benchmark: the same service and tasks, grown to
about 300 team rules (ADR 0031).

35 generated domain modules (inventory, shipping, tax, …) are added to shopcore, each
with a small CRUD API and eight rules anchored to it. The extra rules are plausible
but deliberately avoid the topics of the eight tested rules (time, logging, outbound
HTTP, feature flags, money, error types, ids, migrations), so they neither leak a
hidden rule nor contradict one. The generated code uses none of the hidden helpers.

Everything is generated from a fixed seed, so every run sees the same project.
"""

from __future__ import annotations

import random
import re
from pathlib import Path

SEED = 31
RULES_PER_MODULE = 8

# module, entity, plural, team
MODULES = [
    ("inventory", "stock_item", "stock_items", "fulfilment"),
    ("shipping", "shipment", "shipments", "fulfilment"),
    ("tax", "tax_rule", "tax_rules", "finance"),
    ("catalog", "product", "products", "growth"),
    ("reviews", "review", "reviews", "growth"),
    ("wishlist", "wish", "wishes", "growth"),
    ("loyalty", "loyalty_account", "loyalty_accounts", "growth"),
    ("gift_cards", "gift_card", "gift_cards", "finance"),
    ("returns", "return_request", "return_requests", "support"),
    ("warehouses", "warehouse", "warehouses", "fulfilment"),
    ("suppliers", "supplier", "suppliers", "fulfilment"),
    ("invoices", "invoice", "invoices", "finance"),
    ("subscriptions", "subscription", "subscriptions", "finance"),
    ("notifications", "notification", "notifications", "platform"),
    ("reports", "report", "reports", "data"),
    ("exports", "export_job", "export_jobs", "data"),
    ("imports", "import_job", "import_jobs", "data"),
    ("audit", "audit_entry", "audit_entries", "platform"),
    ("permissions", "role", "roles", "platform"),
    ("sessions", "session", "sessions", "platform"),
    ("quotas", "quota", "quotas", "platform"),
    ("schedules", "schedule", "schedules", "platform"),
    ("webhooks", "webhook", "webhooks", "platform"),
    ("fraud", "fraud_case", "fraud_cases", "finance"),
    ("addresses", "address", "addresses", "support"),
    ("promotions", "promotion", "promotions", "growth"),
    ("carts", "cart", "carts", "growth"),
    ("recommendations", "recommendation", "recommendations", "data"),
    ("bundles", "bundle", "bundles", "growth"),
    ("categories", "category", "categories", "growth"),
    ("tags", "tag", "tags", "growth"),
    ("attachments", "attachment", "attachments", "support"),
    ("tickets", "ticket", "tickets", "support"),
    ("referrals", "referral", "referrals", "growth"),
    ("carriers", "carrier", "carriers", "fulfilment"),
]

# kind, title, body: {plural} in code names, {things} in prose
TEMPLATES = [
    (
        "convention",
        "Write {things} only through {module}.create_{entity}() and archive_{entity}()",
        "Other modules must not call db.put('{module}', ...) directly; the helpers keep the "
        "archived flag consistent.",
    ),
    (
        "decision",
        "{Entity} deletion is soft: archive_{entity}() sets archived, rows are never removed",
        "Support restores archived {things} on request. Never delete from db.TABLES['{module}'].",
    ),
    (
        "constraint",
        "{Entity} names are trimmed and at most {n} characters",
        "Downstream exports cut names longer than {n} without warning; create_{entity}() "
        "enforces it, keep it that way.",
    ),
    (
        "note",
        "shopcore/{module}.py is owned by the {team} team",
        "Ask the {team} team before changing the shape of a {entity} row; their nightly jobs "
        "read it.",
    ),
    (
        "constraint",
        "{Entity} quantities are whole numbers between 0 and {big}",
        "The {team} feed rejects negatives and anything above {big}; validate before saving.",
    ),
    (
        "convention",
        "list_{plural}() returns only active {things}",
        "Callers that need archived {things} ask the {team} team for a separate helper; do not "
        "add a parameter to list_{plural}().",
    ),
    (
        "decision",
        "Batch jobs over {things} handle at most {n} rows per call",
        "Larger batches stall the {team} team's workers; page through list_{plural}() instead.",
    ),
    (
        "constraint",
        "shopcore/{module}.py must not import from shopcore.api",
        "The API layer depends on {module}, not the other way round; an import cycle broke "
        "start-up once.",
    ),
    (
        "convention",
        "New keys on {entity} rows need a default when read",
        "Old {things} rows do not have the new key; read it with row.get(key, default).",
    ),
    (
        "convention",
        "Tests build {things} with create_{entity}(), not hand-made dicts",
        "Hand-made rows miss the archived flag and hide bugs.",
    ),
    (
        "decision",
        "{Entity} names are unique, compared case-insensitively",
        "Duplicate names confused support; check list_{plural}() before creating one.",
    ),
    (
        "constraint",
        "Never change rows returned by list_{plural}() in place",
        "Rows are shared with other callers; copy with dict(row) before changing it.",
    ),
    (
        "note",
        "{Plural} are read by the nightly {team} report",
        "Renaming a key in a {entity} row breaks the report; add new keys instead.",
    ),
    (
        "convention",
        "Functions in shopcore/{module}.py take {entity} ids, not {entity} rows",
        "Passing rows around let stale copies be saved over newer ones.",
    ),
    (
        "decision",
        "Archived {things} stay archived; there is no unarchive in code",
        "Restores go through the {team} team's admin tool, which records who asked.",
    ),
    (
        "convention",
        "Keep shopcore/{module}.py free of module-level state other than constants",
        "Workers are reused between requests; state left in module globals leaked between "
        "customers in a staging test.",
    ),
]

MODULE_CODE = '''"""{Plural}: owned by the {team} team."""

from . import db, ids
from .errors import NotFound

NAME_LIMIT = {n}


def create_{entity}(name: str, quantity: int = 0) -> dict:
    row = {{
        "id": ids.new_id("{prefix}"),
        "name": name.strip()[:NAME_LIMIT],
        "quantity": quantity,
        "archived": False,
    }}
    db.put("{module}", row["id"], row)
    return row


def get_{entity}({entity}_id: str) -> dict:
    row = db.get("{module}", {entity}_id)
    if row is None or row["archived"]:
        raise NotFound(f"{entity} {{{entity}_id}}")
    return row


def list_{plural}() -> list[dict]:
    return [row for row in db.all_rows("{module}") if not row["archived"]]


def archive_{entity}({entity}_id: str) -> None:
    get_{entity}({entity}_id)["archived"] = True
'''


def _words(module: str, entity: str, plural: str, team: str, rng: random.Random) -> dict:
    nice = entity.replace("_", " ")
    return {
        "module": module,
        "entity": entity,
        "plural": plural,
        "things": plural.replace("_", " "),
        "team": team,
        "Entity": nice[:1].upper() + nice[1:],
        "Plural": plural.replace("_", " ")[:1].upper() + plural.replace("_", " ")[1:],
        "n": rng.choice([40, 60, 80, 120]),
        "big": rng.choice([999, 5000, 10000]),
        "prefix": re.sub(r"[^a-z]", "", entity)[:3] + module[:1],
    }


def _plan() -> list[tuple[dict, list[tuple[str, str, str]]]]:
    rng = random.Random(SEED)
    out = []
    for module, entity, plural, team in MODULES:
        words = _words(module, entity, plural, team, rng)
        chosen = rng.sample(TEMPLATES, RULES_PER_MODULE)
        out.append((words, chosen))
    return out


def build(tree: Path) -> None:
    """Add the generated modules to a copied fixture and register their tables."""
    pkg = tree / "shopcore"
    for words, _ in _plan():
        code = MODULE_CODE.format(**words)
        (pkg / f"{words['module']}.py").write_text(code)
    db = pkg / "db.py"
    tables = ", ".join(f'"{w["module"]}": {{}}' for w, _ in _plan())
    text = db.read_text()
    marker = '"customers": {}'
    assert marker in text
    db.write_text(text.replace(marker, f"{marker}, {tables}", 1))


def rules() -> list[dict]:
    """The generated rules, in the rules.json format (never tested directly)."""
    out = []
    for words, chosen in _plan():
        for i, (kind, title, body) in enumerate(chosen):
            out.append(
                {
                    "id": f"s-{words['module']}-{i}",
                    "kind": kind,
                    "title": title.format(**words),
                    "body": body.format(**words),
                    "files": [f"shopcore/{words['module']}.py"],
                    "tested": False,
                }
            )
    return out
