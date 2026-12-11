"""The "scale" variant of the fourth held-out recall set: gymbook grown to about 300
rules.

31 generated studio modules (lockers, towels, saunas, ...) are added to gym/, each with
a small API and eight rules anchored to it: 248 rules. Their shapes and wording follow
the third set's generator, adapted to a gym. They avoid the topics of the tested rules
(money, refunds, members' contact details, quiet hours, bookings, waitlists, trainers,
migrations, changelog, tests as a requirement of a change).

Eight more generated rules are about changes in general, as real rules files have many
of: they use "every", "always", "never" and the like, but about parts of the company
these tasks never touch (infrastructure, the mobile app, dashboards, the marketing
site). They are never applicable to a task here. Total: 38 + 256 = 294 rules.

Everything comes from a fixed seed, so every run sees the same project.
"""

from __future__ import annotations

import random
import re
from pathlib import Path

SEED = 4401
RULES_PER_MODULE = 8

# module, item, items, team
MODULES = [
    ("lockers", "locker", "lockers", "front desk"),
    ("towels", "towel_pack", "towel_packs", "housekeeping"),
    ("saunas", "sauna_slot", "sauna_slots", "wellness"),
    ("pools", "pool_lane", "pool_lanes", "aquatics"),
    ("mats", "yoga_mat", "yoga_mats", "housekeeping"),
    ("bikes", "spin_bike", "spin_bikes", "equipment"),
    ("rowers", "rowing_machine", "rowing_machines", "equipment"),
    ("weights", "weight_rack", "weight_racks", "equipment"),
    ("treadmills", "treadmill", "treadmills", "equipment"),
    ("rooms", "studio_room", "studio_rooms", "facilities"),
    ("showers", "shower_block", "shower_blocks", "facilities"),
    ("parking", "parking_space", "parking_spaces", "facilities"),
    ("cafe", "smoothie", "smoothies", "cafe"),
    ("merch", "merch_item", "merch_items", "retail"),
    ("supplements", "supplement", "supplements", "retail"),
    ("badges", "door_badge", "door_badges", "security"),
    ("cameras", "camera", "cameras", "security"),
    ("first_aid", "first_aid_kit", "first_aid_kits", "safety"),
    ("defibrillators", "defibrillator", "defibrillators", "safety"),
    ("inspections", "inspection", "inspections", "safety"),
    ("playlists", "playlist", "playlists", "music"),
    ("speakers", "speaker", "speakers", "music"),
    ("screens", "info_screen", "info_screens", "it"),
    ("printers", "printer", "printers", "it"),
    ("wifi", "access_point", "access_points", "it"),
    ("uniforms", "uniform_size", "uniform_sizes", "people"),
    ("courses", "staff_course", "staff_courses", "people"),
    ("cleaning", "cleaning_round", "cleaning_rounds", "housekeeping"),
    ("plants", "plant", "plants", "facilities"),
    ("lost_property", "found_item", "found_items", "front desk"),
    ("signage", "sign", "signs", "facilities"),
]

# kind, title, body: {item}/{items} in code names, {words} in prose
TEMPLATES = [
    (
        "convention",
        "Build {words} with {module}.make_{item}()",
        "It fills in the studio code and the retired flag; ad-hoc dicts miss both.",
    ),
    (
        "constraint",
        "A {phrase} reference is {n} characters long",
        "The {team} team's kiosks read fixed-length references.",
    ),
    (
        "note",
        "gym/{module}.py belongs to the {team} team",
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
        "gym/{module}.py must not import gym.api",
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
        "Functions in gym/{module}.py take ids, not rows",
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
        "gym/{module}.py keeps no module-level cache besides the counter",
        "A cached {phrase} once leaked from one studio to another.",
    ),
    (
        "decision",
        "{Phrase} names are unique per studio, ignoring case",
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

# Rules about changes in general, for parts of the company outside these tasks.
GENERAL = [
    (
        "instruction",
        "Every Terraform change is applied by CI, never from a laptop",
        "Open a pull request; the infra pipeline plans and applies it.",
        ["infra/main.tf"],
    ),
    (
        "convention",
        "Each mobile app release bumps the build number",
        "Edit mobile/version.txt; the app stores reject a repeated build number.",
        ["mobile/version.txt"],
    ),
    (
        "instruction",
        "All dashboard changes are reviewed by the ops team",
        "Ask in #ops before merging a change to ops/dashboards.json.",
        ["ops/dashboards.json"],
    ),
    (
        "convention",
        "Always label data-warehouse model changes for analytics",
        "The analytics team reruns their models when the label is present.",
        [],
    ),
    (
        "instruction",
        "Never change the marketing site's wording without the brand team",
        "site/ is published by the brand team; open the change as a draft for them.",
        ["site/index.html"],
    ),
    (
        "convention",
        "Every on-call handover note goes in ops/handover.md",
        "Newest first, with the date and who is handing over.",
        ["ops/handover.md"],
    ),
    (
        "instruction",
        "Any new push notification in the mobile app goes through localisation",
        "The localisation team adds the strings for all six languages before release.",
        [],
    ),
    (
        "constraint",
        "Docker image changes always pin the base image by digest",
        "A moving tag broke the build twice.",
        ["Dockerfile"],
    ),
]

EXTRA_FILES = {
    "infra/main.tf": "# studio infrastructure\n",
    "mobile/version.txt": "412\n",
    "ops/dashboards.json": "{}\n",
    "site/index.html": "<h1>gymbook</h1>\n",
    "ops/handover.md": "# On-call handover\n",
    "Dockerfile": "FROM python:3.12-slim\n",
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


def _plan() -> list[tuple[dict, list[tuple[str, str, str]]]]:
    rng = random.Random(SEED)
    out = []
    for module, item, items, team in MODULES:
        words = _words(module, item, items, team, rng)
        out.append((words, rng.sample(TEMPLATES, RULES_PER_MODULE)))
    return out


def build(tree: Path) -> None:
    """Add the generated modules and the files the general rules name."""
    for words, _ in _plan():
        (tree / "gym" / f"{words['module']}.py").write_text(MODULE_CODE.format(**words))
    for name, text in EXTRA_FILES.items():
        path = tree / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


def rules() -> list[dict]:
    """The generated rules, in the rules.json format (never applicable to a task)."""
    out = []
    for words, chosen in _plan():
        for i, (kind, title, body) in enumerate(chosen):
            out.append(
                {
                    "id": f"g-{words['module']}-{i}",
                    "kind": kind,
                    "title": title.format(**words),
                    "body": body.format(**words),
                    "files": [f"gym/{words['module']}.py"],
                }
            )
    for i, (kind, title, body, files) in enumerate(GENERAL):
        out.append(
            {"id": f"g-general-{i}", "kind": kind, "title": title, "body": body, "files": files}
        )
    return out
