"""The "scale" variant of the seventh held-out recall set: boxoffice grown to about 300
rules.

31 generated back-of-house modules (cloakroom, bars, lighting, ...) are added to
boxoffice/, each with a small API and eight rules anchored to it: 248 rules. Their
shapes and wording follow the fourth set's generator, adapted to venues. They avoid the
topics of the tested rules (seats, orders, money, refunds, payments, tickets, emails,
translations, the partner API, migrations, dependencies, changelog, tests, lint, type
hints, dates of birth).

Nine more generated rules are about changes of particular kinds, as real rules files
have many of: infrastructure, containers, CI, the mobile apps, dashboards, the data
warehouse, the marketing site. Some use the same words as the tested kinds ("schema",
"translated", "package", "API") on purpose. None applies to a task here. Total:
40 + 257 = 297 rules.

Everything comes from a fixed seed, so every run sees the same project.
"""

from __future__ import annotations

import random
import re
from pathlib import Path

SEED = 7707
RULES_PER_MODULE = 8

# module, item, items, team
MODULES = [
    ("cloakroom", "coat_tag", "coat_tags", "front of house"),
    ("bars", "bar_till", "bar_tills", "bars"),
    ("merch", "merch_stand", "merch_stands", "retail"),
    ("programmes", "programme", "programmes", "retail"),
    ("parking", "parking_bay", "parking_bays", "facilities"),
    ("lighting", "lighting_rig", "lighting_rigs", "technical"),
    ("sound", "sound_desk", "sound_desks", "technical"),
    ("rigging", "rigging_point", "rigging_points", "technical"),
    ("stewards", "steward_shift", "steward_shifts", "front of house"),
    ("security", "bag_search", "bag_searches", "security"),
    ("first_aid", "first_aid_post", "first_aid_posts", "safety"),
    ("lost_property", "found_item", "found_items", "front of house"),
    ("signage", "sign", "signs", "facilities"),
    ("cleaning", "cleaning_round", "cleaning_rounds", "housekeeping"),
    ("catering", "rider_meal", "rider_meals", "catering"),
    ("green_rooms", "green_room", "green_rooms", "artist liaison"),
    ("dressing_rooms", "dressing_room", "dressing_rooms", "artist liaison"),
    ("rehearsals", "rehearsal_slot", "rehearsal_slots", "programming"),
    ("tours", "backstage_tour", "backstage_tours", "learning"),
    ("posters", "poster_site", "poster_sites", "marketing"),
    ("photographers", "photo_pass", "photo_passes", "press"),
    ("press", "press_list", "press_lists", "press"),
    ("riders", "tech_rider", "tech_riders", "technical"),
    ("backline", "backline_item", "backline_items", "technical"),
    ("generators", "generator", "generators", "facilities"),
    ("barriers", "crowd_barrier", "crowd_barriers", "safety"),
    ("radios", "radio", "radios", "front of house"),
    ("uniforms", "uniform_size", "uniform_sizes", "people"),
    ("keys", "key_set", "key_sets", "facilities"),
    ("plants", "plant", "plants", "facilities"),
    ("deliveries", "delivery_slot", "delivery_slots", "logistics"),
]

# kind, title, body: {item}/{items} in code names, {words} in prose
TEMPLATES = [
    (
        "convention",
        "Build {words} with {module}.make_{item}()",
        "It fills in the venue code and the retired flag; ad-hoc dicts miss both.",
    ),
    (
        "constraint",
        "A {phrase} reference is {n} characters long",
        "The {team} team's scanners read fixed-length references.",
    ),
    (
        "note",
        "boxoffice/{module}.py belongs to the {team} team",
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
        "boxoffice/{module}.py must not import boxoffice.api",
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
        "Functions in boxoffice/{module}.py take ids, not rows",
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
        "boxoffice/{module}.py keeps no module-level cache besides the counter",
        "A cached {phrase} once leaked from one venue to another.",
    ),
    (
        "decision",
        "{Phrase} names are unique per venue, ignoring case",
        "Duplicates confused the {team} team's daily briefing.",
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

# Rules about changes of particular kinds, for parts of the company outside these tasks.
GENERAL = [
    (
        "instruction",
        "Terraform changes are applied by CI, never from a laptop",
        "Open a pull request; the infra pipeline plans and applies it.",
        ["infra/main.tf"],
    ),
    (
        "constraint",
        "Container base images are pinned by digest",
        "A moving tag broke the image build twice.",
        ["Dockerfile"],
    ),
    (
        "convention",
        "Each mobile app release bumps the build number",
        "Edit mobile/version.txt; the app stores reject a repeated build number.",
        ["mobile/version.txt"],
    ),
    (
        "instruction",
        "Changes to the ops dashboards are reviewed by the ops team",
        "Ask in #ops before merging a change to ops/dashboards.json.",
        ["ops/dashboards.json"],
    ),
    (
        "instruction",
        "Changes to the warehouse loader's schema are announced in #data",
        "The analysts' nightly models read those tables.",
        [],
    ),
    (
        "convention",
        "Strings in the iOS and Android apps are translated by the agency before release",
        "Send new strings to the agency a week before the release branch is cut.",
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
        "New packages in the mobile apps need the security team's review",
        "List them in the release ticket with their licence.",
        [],
    ),
    (
        "convention",
        "Every CI workflow change is tested on a branch first",
        "Push the workflow to a branch and run it there before merging.",
        [".github/workflows/ci.yml"],
    ),
]

EXTRA_FILES = {
    "infra/main.tf": "# venue infrastructure\n",
    "Dockerfile": "FROM python:3.12-slim\n",
    "mobile/version.txt": "88\n",
    "ops/dashboards.json": "{}\n",
    "site/index.html": "<h1>boxoffice</h1>\n",
    ".github/workflows/ci.yml": "on: [push]\n",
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
        (tree / "boxoffice" / f"{words['module']}.py").write_text(MODULE_CODE.format(**words))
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
                    "files": [f"boxoffice/{words['module']}.py"],
                }
            )
    for i, (kind, title, body, files) in enumerate(GENERAL):
        out.append(
            {"id": f"g-general-{i}", "kind": kind, "title": title, "body": body, "files": files}
        )
    return out
