"""The "scale" variant of the held-out recall set: clinicbook grown to about 300 rules.

32 generated clinic modules (waitlist, rooms, vaccinations, …) are added to clinic/,
each with a small API and eight rules anchored to it. The generated rules avoid the
topics of the eight tested rules (messaging consent, the outbox, time zones, patient
audit, configuration, slot lengths, personal data in errors and logs, forgetting
patients), so they neither give a tested rule away nor contradict one. Their wording
is new: it does not reuse the templates of scripts/memory_bench/scale.py, which the
ranking was tuned against.

Everything comes from a fixed seed, so every run sees the same project.
"""

from __future__ import annotations

import random
import re
from pathlib import Path

SEED = 2026
RULES_PER_MODULE = 8

# module, record, plural, squad
MODULES = [
    ("waitlist", "waitlist_entry", "waitlist_entries", "front desk"),
    ("rooms", "room", "rooms", "facilities"),
    ("equipment", "device", "devices", "facilities"),
    ("referrals", "referral", "referrals", "clinical"),
    ("prescriptions", "prescription", "prescriptions", "clinical"),
    ("vaccinations", "vaccination", "vaccinations", "clinical"),
    ("allergies", "allergy", "allergies", "clinical"),
    ("insurers", "insurer", "insurers", "billing"),
    ("claims", "claim", "claims", "billing"),
    ("price_lists", "price_entry", "price_entries", "billing"),
    ("discounts", "discount_code", "discount_codes", "billing"),
    ("documents", "document", "documents", "records"),
    ("forms", "intake_form", "intake_forms", "records"),
    ("surveys", "survey", "surveys", "quality"),
    ("feedback", "feedback_note", "feedback_notes", "quality"),
    ("incidents", "incident", "incidents", "quality"),
    ("rota", "shift", "shifts", "operations"),
    ("leave", "leave_request", "leave_requests", "operations"),
    ("training", "course", "courses", "operations"),
    ("suppliers", "supplier", "suppliers", "operations"),
    ("stock", "stock_line", "stock_lines", "operations"),
    ("locations", "location", "locations", "facilities"),
    ("services", "service", "services", "clinical"),
    ("specialties", "specialty", "specialties", "clinical"),
    ("labs", "lab_order", "lab_orders", "clinical"),
    ("imaging", "scan_request", "scan_requests", "clinical"),
    ("translators", "translator", "translators", "front desk"),
    ("transport", "transport_booking", "transport_bookings", "front desk"),
    ("kiosks", "kiosk", "kiosks", "facilities"),
    ("dashboards", "dashboard_tile", "dashboard_tiles", "data"),
    ("benchmarks", "benchmark", "benchmarks", "data"),
    ("archives", "archive_box", "archive_boxes", "records"),
]

# kind, title, body: {record}/{plural} in code names, {things} in prose
TEMPLATES = [
    (
        "convention",
        "Only {module}.add_{record}() and retire_{record}() write the {module} table",
        "Code elsewhere must not call db.put('{module}', ...) itself: the helpers fill in "
        "the retired flag and the code field.",
    ),
    (
        "constraint",
        "{Record} codes are upper-case and at most {n} characters long",
        "The {squad} squad prints codes on labels with a fixed width; add_{record}() "
        "enforces this.",
    ),
    (
        "note",
        "clinic/{module}.py belongs to the {squad} squad",
        "Talk to the {squad} squad before changing what a {record} row holds; their "
        "spreadsheets import it every week.",
    ),
    (
        "decision",
        "{Plural} are retired, never removed from the table",
        "retire_{record}() sets retired=True. The {squad} squad sometimes needs an old "
        "{record} back.",
    ),
    (
        "convention",
        "find_{plural}() leaves retired {things} out",
        "If a screen needs retired {things}, add a separate helper; do not give "
        "find_{plural}() a flag.",
    ),
    (
        "constraint",
        "clinic/{module}.py may not import clinic.api",
        "api depends on {module}; importing the other way created a cycle that stopped "
        "the service from starting.",
    ),
    (
        "decision",
        "Bulk jobs over {things} work in chunks of {n}",
        "Bigger chunks hold the table lock too long for the {squad} squad's screens.",
    ),
    (
        "convention",
        "Read keys added later to {record} rows with row.get(key, default)",
        "Rows written before the key existed do not have it.",
    ),
    (
        "note",
        "The {squad} squad's weekly extract reads {things}",
        "Renaming a key on a {record} row breaks the extract; add a key instead.",
    ),
    (
        "constraint",
        "A {record}'s capacity is between 1 and {big}",
        "Anything outside that range is a typing mistake; add_{record}() refuses it.",
    ),
    (
        "convention",
        "Helpers in clinic/{module}.py take {record} ids rather than whole rows",
        "Handing rows around let an outdated copy overwrite a newer one.",
    ),
    (
        "decision",
        "Only the {squad} squad's admin page brings a retired {record} back",
        "There is no un-retire function in the code base on purpose.",
    ),
    (
        "convention",
        "Tests create {things} with add_{record}(), never literal dicts",
        "Literal rows miss the retired flag and the code field.",
    ),
    (
        "constraint",
        "Copy rows from find_{plural}() before changing them",
        "The rows are shared between callers in the same worker.",
    ),
    (
        "convention",
        "clinic/{module}.py keeps no module-level caches",
        "Workers are reused between clinics; a cache leaked one clinic's {things} into "
        "another's screen during a pilot.",
    ),
    (
        "decision",
        "{Record} labels are unique per location, ignoring case",
        "Two {things} with the same label confused the {squad} squad.",
    ),
]

MODULE_CODE = '''"""{Plural}: maintained by the {squad} squad."""

from . import db

CODE_LIMIT = {n}
_counter = [0]


def add_{record}(label: str, capacity: int = 1) -> dict:
    _counter[0] += 1
    row = {{
        "id": "{prefix}-" + str(_counter[0]),
        "code": label.strip().upper()[:CODE_LIMIT],
        "label": label.strip(),
        "capacity": capacity,
        "retired": False,
    }}
    db.put("{module}", row["id"], row)
    return row


def find_{plural}() -> list[dict]:
    return [row for row in db.rows("{module}") if not row["retired"]]


def retire_{record}({record}_id: str) -> None:
    row = db.get("{module}", {record}_id)
    if row is not None:
        row["retired"] = True
'''


def _words(module: str, record: str, plural: str, squad: str, rng: random.Random) -> dict:
    nice, many = record.replace("_", " "), plural.replace("_", " ")
    return {
        "module": module,
        "record": record,
        "plural": plural,
        "things": many,
        "squad": squad,
        "Record": nice[:1].upper() + nice[1:],
        "Plural": many[:1].upper() + many[1:],
        "n": rng.choice([8, 12, 16, 24]),
        "big": rng.choice([50, 200, 1000]),
        "prefix": re.sub(r"[^a-z]", "", module)[:4],
    }


def _plan() -> list[tuple[dict, list[tuple[str, str, str]]]]:
    rng = random.Random(SEED)
    out = []
    for module, record, plural, squad in MODULES:
        words = _words(module, record, plural, squad, rng)
        out.append((words, rng.sample(TEMPLATES, RULES_PER_MODULE)))
    return out


def build(tree: Path) -> None:
    """Add the generated modules to a copied fixture and register their tables."""
    pkg = tree / "clinic"
    plan = _plan()
    for words, _ in plan:
        (pkg / f"{words['module']}.py").write_text(MODULE_CODE.format(**words))
    db = pkg / "db.py"
    text = db.read_text()
    marker = '    "outbox": {},\n'
    assert marker in text
    tables = "".join(f'    "{w["module"]}": {{}},\n' for w, _ in plan)
    db.write_text(text.replace(marker, marker + tables, 1))


def rules() -> list[dict]:
    """The generated rules, in the rules.json format (never the target of a task)."""
    out = []
    for words, chosen in _plan():
        for i, (kind, title, body) in enumerate(chosen):
            out.append(
                {
                    "id": f"g-{words['module']}-{i}",
                    "kind": kind,
                    "title": title.format(**words),
                    "body": body.format(**words),
                    "files": [f"clinic/{words['module']}.py"],
                }
            )
    return out
