"""The "scale" variant of the sixth held-out recall set: paydesk grown to about
300 rules, with crowded files.

31 generated back-office modules (rotas, desks, invoices, ...) are added to pay/, each
with a small API and eight rules anchored to it: 248 rules. Their shapes follow the
fourth set's generator, adapted to a payroll company. Two of the sixteen templates are marked
high severity (`severity:high`), as a team would mark import cycles and range checks,
so about one generated rule in six is high severity (40 of 248) and the ranking cannot simply
bring in every high-severity rule it sees.

Real repositories pile notes onto their central files. So four more generated rules
are anchored to each of the eight files the tasks change (payroll_run, employees,
api, tax, pensions, payslips, notify, timesheets): ownership, history and review notes
that never apply to a task. They compete with the tested rules for the per-file cap.
Total: 40 + 248 + 32 = 320 rules.

Everything comes from a fixed seed, so every run sees the same project.
"""

from __future__ import annotations

import random
import re
from pathlib import Path

SEED = 6601
RULES_PER_MODULE = 8
HIGH = ["severity:high"]
HIGH_TEMPLATES = {5, 9}  # "must not import pay.api", "priority is a whole number"

# module, item, items, team
MODULES = [
    ("rotas", "shift", "shifts", "support"),
    ("desks", "hot_desk", "hot_desks", "office"),
    ("uniforms", "lanyard", "lanyards", "office"),
    ("courses", "staff_course", "staff_courses", "people"),
    ("cleaning", "cleaning_round", "cleaning_rounds", "office"),
    ("invoices", "invoice", "invoices", "finance"),
    ("credit_notes", "credit_note", "credit_notes", "finance"),
    ("suppliers", "supplier", "suppliers", "buying"),
    ("promotions", "promotion", "promotions", "marketing"),
    ("webinars", "webinar", "webinars", "marketing"),
    ("referrals", "referral", "referrals", "marketing"),
    ("printers", "printer", "printers", "it"),
    ("laptops", "laptop", "laptops", "it"),
    ("wifi", "access_point", "access_points", "it"),
    ("screens", "info_screen", "info_screens", "it"),
    ("tickets", "support_ticket", "support_tickets", "support"),
    ("macros", "reply_macro", "reply_macros", "support"),
    ("callbacks", "callback", "callbacks", "support"),
    ("meeting_rooms", "meeting_room", "meeting_rooms", "office"),
    ("signage", "sign", "signs", "office"),
    ("parking", "parking_space", "parking_spaces", "office"),
    ("keys", "key_holder", "key_holders", "security"),
    ("alarms", "alarm_code", "alarm_codes", "security"),
    ("badges", "door_badge", "door_badges", "security"),
    ("complaints", "complaint", "complaints", "customer care"),
    ("surveys", "survey", "surveys", "customer care"),
    ("partners", "partner", "partners", "sales"),
    ("demos", "demo_slot", "demo_slots", "sales"),
    ("quotes", "quote", "quotes", "sales"),
    ("newsletters", "newsletter", "newsletters", "marketing"),
    ("lost_property", "found_item", "found_items", "office"),
]

# kind, title, body: {item}/{items} in code names, {words} in prose
TEMPLATES = [
    (
        "convention",
        "Build {words} with {module}.make_{item}()",
        "It fills in the branch code and the retired flag; ad-hoc dicts miss both.",
    ),
    (
        "constraint",
        "A {phrase} reference is {n} characters long",
        "The {team} team's scanners read fixed-length references.",
    ),
    (
        "note",
        "pay/{module}.py belongs to the {team} team",
        "Check with the {team} team before renaming {phrase} fields; their reports read them.",
    ),
    (
        "decision",
        "{Words} are retired, never removed",
        "retire_{item}() sets retired=True; the {team} team brings old {words} back now and then.",
    ),
    (
        "convention",
        "all_{items}() skips retired {words}",
        "Add a separate function where retired {words} are needed rather than a flag.",
    ),
    (
        "constraint",
        "pay/{module}.py must not import pay.api",
        "api imports {module}; importing it back caused a cycle at start-up.",
    ),
    (
        "decision",
        "Nightly jobs handle at most {n} {words} per batch",
        "Bigger batches stalled the {team} team's screens.",
    ),
    (
        "convention",
        "Newer {phrase} fields are read with row.get and a default",
        "Rows written before a field existed do not have it.",
    ),
    (
        "note",
        "The {team} team copies {words} into its weekly report",
        "Renaming a {phrase} field breaks that report; add fields instead.",
    ),
    (
        "constraint",
        "A {phrase}'s priority is a whole number from 1 to {big}",
        "make_{item}() refuses anything else; other values were always typing mistakes.",
    ),
    (
        "convention",
        "Functions in pay/{module}.py take ids, not rows",
        "Rows passed from function to function went stale.",
    ),
    (
        "decision",
        "Only the {team} team can bring back a retired {phrase}",
        "There is on purpose no function for it in the code.",
    ),
    (
        "convention",
        "Tests build {words} with make_{item}()",
        "Hand-written dicts in tests skip the retired flag.",
    ),
    (
        "constraint",
        "Copy the list from all_{items}() before changing it",
        "Workers share the same row objects.",
    ),
    (
        "convention",
        "pay/{module}.py keeps no module-level cache besides the counter",
        "A cached {phrase} once leaked from one branch to another.",
    ),
    (
        "decision",
        "{Phrase} names are unique per branch, ignoring case",
        "Duplicates confused the {team} team's morning stand-up.",
    ),
]

MODULE_CODE = '''"""{Words}: looked after by the {team} team."""

from . import db

REFERENCE_LENGTH = {n}


def make_{item}(name: str, priority: int = 1) -> dict:
    row = {{
        "reference": name.strip().upper()[:REFERENCE_LENGTH],
        "name": name.strip(),
        "priority": priority,
        "retired": False,
    }}
    db.execute("INSERT INTO {module} (reference, name, priority, retired) VALUES (?, ?, ?, 0)",
               row["reference"], row["name"], priority)
    return row


def all_{items}() -> list[dict]:
    return [dict(r) for r in db.fetch("SELECT * FROM {module} WHERE retired = 0")]


def retire_{item}({item}_id: int) -> None:
    db.execute("UPDATE {module} SET retired = 1 WHERE id = ?", {item}_id)
'''


# Notes on the files the tasks change: never applicable to a task.
CROWD_FILES = [
    "payroll_run",
    "employees",
    "api",
    "tax",
    "pensions",
    "payslips",
    "notify",
    "timesheets",
]
CROWD = [
    (
        "note",
        "pay/{name}.py is owned by the {team} team",
        "Ask them before a large refactor of pay/{name}.py.",
    ),
    (
        "note",
        "pay/{name}.py was split out of the old monolith in 2022",
        "Some names still follow the monolith's style; rename them only in their own change.",
    ),
    (
        "note",
        "Changes to pay/{name}.py are reviewed on Thursdays",
        "The {team} team batches reviews of it.",
    ),
    (
        "convention",
        "pay/{name}.py logs through its module logger",
        "logging.getLogger(__name__); the log shipper groups by logger name.",
    ),
]
CROWD_TEAMS = {
    "payroll_run": "payroll",
    "employees": "people",
    "api": "apps",
    "tax": "compliance",
    "pensions": "compliance",
    "payslips": "payroll",
    "notify": "apps",
    "timesheets": "payroll",
}


def _words(module: str, item: str, items: str, team: str, rng: random.Random) -> dict:
    phrase, words = item.replace("_", " "), items.replace("_", " ")
    return {
        "module": module,
        "item": item,
        "items": items,
        "phrase": phrase,
        "words": words,
        "team": team,
        "Phrase": phrase[:1].upper() + phrase[1:],
        "Words": words[:1].upper() + words[1:],
        "n": rng.choice([4, 6, 8, 10]),
        "big": rng.choice([5, 20, 250]),
        "prefix": re.sub(r"[^a-z]", "", module)[:3],
    }


def _plan() -> list[tuple[dict, list[int]]]:
    rng = random.Random(SEED)
    out = []
    for module, item, items, team in MODULES:
        words = _words(module, item, items, team, rng)
        out.append((words, rng.sample(range(len(TEMPLATES)), RULES_PER_MODULE)))
    return out


def build(tree: Path) -> None:
    """Add the generated modules."""
    for words, _ in _plan():
        (tree / "pay" / f"{words['module']}.py").write_text(MODULE_CODE.format(**words))


def rules() -> list[dict]:
    """The generated rules, in the rules.json format (never applicable to a task)."""
    out = []
    for words, chosen in _plan():
        for i, t in enumerate(chosen):
            kind, title, body = TEMPLATES[t]
            rule = {
                "id": f"g-{words['module']}-{i}",
                "kind": kind,
                "title": title.format(**words),
                "body": body.format(**words),
                "files": [f"pay/{words['module']}.py"],
            }
            if t in HIGH_TEMPLATES:
                rule["tags"] = list(HIGH)
            out.append(rule)
    for name in CROWD_FILES:
        for i, (kind, title, body) in enumerate(CROWD):
            fill = {"name": name, "team": CROWD_TEAMS[name]}
            out.append(
                {
                    "id": f"g-crowd-{name}-{i}",
                    "kind": kind,
                    "title": title.format(**fill),
                    "body": body.format(**fill),
                    "files": [f"pay/{name}.py"],
                }
            )
    return out
