"""The "scale" variant of the third held-out recall set: parceldepot grown to about
300 rules.

32 generated depot modules (lockers, pallets, forklifts, …) are added to depot/, each
with a small API and eight rules anchored to it. The generated rules avoid the topics
of the eight tested rules (customs, batteries and flights, quiet hours for messages,
paying back returns, hand-made status changes, driving time, licence numbers in logs,
repeat-safe courier calls), so they neither give a tested rule away nor contradict one.
The rule shapes follow the second set's generator; the wording is new.

Everything comes from a fixed seed, so every run sees the same project.
"""

from __future__ import annotations

import random
import re
from pathlib import Path

SEED = 3301
RULES_PER_MODULE = 8

# module, item, items, team
MODULES = [
    ("lockers", "locker", "lockers", "last mile"),
    ("pallets", "pallet", "pallets", "yard"),
    ("cages", "roll_cage", "roll_cages", "yard"),
    ("docks", "dock_door", "dock_doors", "yard"),
    ("forklifts", "forklift", "forklifts", "site safety"),
    ("yards", "yard_slot", "yard_slots", "yard"),
    ("trailers", "trailer", "trailers", "linehaul"),
    ("seals", "trailer_seal", "trailer_seals", "linehaul"),
    ("manifests", "manifest", "manifests", "linehaul"),
    ("collections", "collection", "collections", "first mile"),
    ("insurance_cover", "cover_band", "cover_bands", "commercial"),
    ("surcharges", "surcharge", "surcharges", "commercial"),
    ("tolls", "toll_zone", "toll_zones", "fleet"),
    ("depots", "depot_site", "depot_sites", "network"),
    ("sorters", "sorter_chute", "sorter_chutes", "engineering"),
    ("conveyors", "conveyor", "conveyors", "engineering"),
    ("bins", "sort_bin", "sort_bins", "engineering"),
    ("totes", "tote", "totes", "warehouse"),
    ("uniforms", "uniform_size", "uniform_sizes", "people"),
    ("training", "course", "courses", "people"),
    ("inspections", "inspection", "inspections", "site safety"),
    ("tyres", "tyre_check", "tyre_checks", "fleet"),
    ("padlocks", "padlock", "padlocks", "security"),
    ("parking_bays", "parking_bay", "parking_bays", "fleet"),
    ("weighbridges", "weighbridge", "weighbridges", "yard"),
    ("fuel_cards", "fuel_card", "fuel_cards", "fleet"),
    ("gate_passes", "gate_pass", "gate_passes", "security"),
    ("canteen", "menu_item", "menu_items", "facilities"),
    ("lost_property", "found_item", "found_items", "facilities"),
    ("signage", "sign", "signs", "facilities"),
    ("printers", "printer", "printers", "it"),
    ("radios", "radio", "radios", "it"),
]

# kind, title, body: {item}/{items} in code names, {words} in prose
TEMPLATES = [
    (
        "convention",
        "Build {words} with {module}.make_{item}()",
        "It fills in the site code and the retired flag; ad-hoc dicts miss both.",
    ),
    (
        "constraint",
        "A {phrase} reference is {n} characters long",
        "The {team} team's scanners read fixed-length references.",
    ),
    (
        "note",
        "depot/{module}.py belongs to the {team} team",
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
        "depot/{module}.py must not import depot.api",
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
        "Functions in depot/{module}.py take ids, not rows",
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
        "depot/{module}.py keeps no module-level cache besides the counter",
        "A cached {phrase} once leaked from one site to another.",
    ),
    (
        "decision",
        "{Phrase} names are unique per site, ignoring case",
        "Duplicates confused the {team} team's morning stand-up.",
    ),
]

MODULE_CODE = '''"""{Words}: looked after by the {team} team."""

from . import storage

REFERENCE_LENGTH = {n}
_made = [0]


def make_{item}(name: str, priority: int = 1) -> dict:
    _made[0] += 1
    row = {{
        "id": "{prefix}" + str(_made[0]),
        "reference": name.strip().upper()[:REFERENCE_LENGTH],
        "name": name.strip(),
        "priority": priority,
        "retired": False,
    }}
    return storage.save("{module}", row)


def all_{items}() -> list[dict]:
    return storage.select("{module}", retired=False)


def retire_{item}({item}_id: str) -> None:
    row = storage.load("{module}", {item}_id)
    if row is not None:
        row["retired"] = True
'''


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
    """Add the generated modules to a copied fixture and register their tables."""
    pkg = tree / "depot"
    plan = _plan()
    for words, _ in plan:
        (pkg / f"{words['module']}.py").write_text(MODULE_CODE.format(**words))
    storage = pkg / "storage.py"
    text = storage.read_text()
    marker = '    "audit": {},\n'
    assert marker in text
    tables = "".join(f'    "{w["module"]}": {{}},\n' for w, _ in plan)
    storage.write_text(text.replace(marker, marker + tables, 1))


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
                    "files": [f"depot/{words['module']}.py"],
                }
            )
    return out
