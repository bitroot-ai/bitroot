"""The "scale" variant of the second held-out recall set: newsdesk grown to about 300
rules.

32 generated newsroom modules (podcasts, puzzles, obituaries, …) are added to
newsroom/, each with a small API and eight rules anchored to it. The generated rules
avoid the topics of the eight tested rules (the CDN, embargoes, push alerts, image
licences, cleaning reader text, view-count lists, closing accounts, legal
corrections), so they neither give a tested rule away nor contradict one. Their wording
is new: it reuses neither scripts/memory_bench/scale.py nor scripts/recall_holdout/
scale.py.

Everything comes from a fixed seed, so every run sees the same project.
"""

from __future__ import annotations

import random
import re
from pathlib import Path

SEED = 1207
RULES_PER_MODULE = 8

# module, item, items, desk
MODULES = [
    ("podcasts", "episode", "episodes", "audio"),
    ("puzzles", "crossword", "crosswords", "features"),
    ("obituaries", "obituary", "obituaries", "features"),
    ("weather", "forecast", "forecasts", "data"),
    ("elections", "race", "races", "politics"),
    ("polls", "poll_result", "poll_results", "politics"),
    ("markets", "ticker", "tickers", "business"),
    ("sports_scores", "fixture", "fixtures", "sport"),
    ("league_tables", "standing", "standings", "sport"),
    ("recipes", "recipe", "recipes", "lifestyle"),
    ("reviews", "review_card", "review_cards", "culture"),
    ("listings", "event_listing", "event_listings", "culture"),
    ("letters", "letter", "letters", "opinion"),
    ("columns", "column_slot", "column_slots", "opinion"),
    ("tips", "tip", "tips", "investigations"),
    ("sources", "source_contact", "source_contacts", "investigations"),
    ("wire", "wire_item", "wire_items", "wire desk"),
    ("syndication", "partner_feed", "partner_feeds", "wire desk"),
    ("print_pages", "page_plan", "page_plans", "print"),
    ("ad_slots", "ad_slot", "ad_slots", "commercial"),
    ("sponsors", "sponsor", "sponsors", "commercial"),
    ("events", "ticketed_event", "ticketed_events", "commercial"),
    ("archive", "archive_issue", "archive_issues", "library"),
    ("tags", "tag", "tags", "library"),
    ("topics", "topic_page", "topic_pages", "library"),
    ("authors", "author_profile", "author_profiles", "newsroom ops"),
    ("shifts", "desk_shift", "desk_shifts", "newsroom ops"),
    ("budgets", "story_budget", "story_budgets", "newsroom ops"),
    ("translations", "translation", "translations", "international"),
    ("maps", "map_layer", "map_layers", "graphics"),
    ("charts", "chart_spec", "chart_specs", "graphics"),
    ("video", "clip", "clips", "video"),
]

# kind, title, body: {item}/{items} in code names, {words} in prose
TEMPLATES = [
    (
        "convention",
        "Create {words} only through {module}.new_{item}()",
        "It sets the desk code and the hidden flag; hand-built dicts skip both.",
    ),
    (
        "constraint",
        "A {phrase}'s desk code has exactly {n} letters",
        "The {desk} desk's planning board sorts on fixed-width codes.",
    ),
    (
        "note",
        "newsroom/{module}.py is looked after by the {desk} desk",
        "Ask the {desk} desk before changing the fields of a {phrase}; their tools read them.",
    ),
    (
        "decision",
        "{Words} are hidden rather than dropped",
        "hide_{item}() sets hidden=True; the {desk} desk restores old {words} now and then.",
    ),
    (
        "convention",
        "list_{items}() never returns hidden {words}",
        "Write a second function for screens that need hidden {words}; no extra arguments.",
    ),
    (
        "constraint",
        "newsroom/{module}.py must not import newsroom.web",
        "web imports {module}; the reverse import made a cycle at start-up.",
    ),
    (
        "decision",
        "Batch jobs touch at most {n} {words} per pass",
        "Larger passes slowed the {desk} desk's screens to a crawl.",
    ),
    (
        "convention",
        "Fields added to {phrase} rows later are read with a fallback",
        "Use row.get(name, fallback); older rows were saved without them.",
    ),
    (
        "note",
        "The {desk} desk exports {words} to a spreadsheet every Monday",
        "Renaming a field on a {phrase} breaks their export; add new fields instead.",
    ),
    (
        "constraint",
        "A {phrase}'s weight is a whole number from 1 to {big}",
        "new_{item}() turns down anything else; such values were always typos.",
    ),
    (
        "convention",
        "Functions in newsroom/{module}.py take ids, not rows",
        "Passing rows around let a stale copy win over a fresh one.",
    ),
    (
        "decision",
        "Only the {desk} desk's tools can unhide a {phrase}",
        "There is deliberately no unhide function in the code.",
    ),
    (
        "convention",
        "Tests make {words} with new_{item}()",
        "Literal dicts in tests miss the hidden flag.",
    ),
    (
        "constraint",
        "Copy what list_{items}() returns before modifying it",
        "The same row objects are shared by every caller in a worker.",
    ),
    (
        "convention",
        "No module-level state in newsroom/{module}.py besides the counter",
        "Workers serve several editions; cached {words} leaked between editions once.",
    ),
    (
        "decision",
        "{Phrase} names are unique within a desk, case-insensitively",
        "Duplicate names confused the {desk} desk's planning meeting.",
    ),
]

MODULE_CODE = '''"""{Words}: looked after by the {desk} desk."""

from . import storage

CODE_LETTERS = {n}
_made = [0]


def new_{item}(name: str, weight: int = 1) -> dict:
    _made[0] += 1
    row = {{
        "id": "{prefix}" + str(_made[0]),
        "code": name.strip().upper()[:CODE_LETTERS],
        "name": name.strip(),
        "weight": weight,
        "hidden": False,
    }}
    return storage.save("{module}", row)


def list_{items}() -> list[dict]:
    return storage.select("{module}", hidden=False)


def hide_{item}({item}_id: str) -> None:
    row = storage.load("{module}", {item}_id)
    if row is not None:
        row["hidden"] = True
'''


def _words(module: str, item: str, items: str, desk: str, rng: random.Random) -> dict:
    phrase, words = item.replace("_", " "), items.replace("_", " ")
    return {
        "module": module,
        "item": item,
        "items": items,
        "phrase": phrase,
        "words": words,
        "desk": desk,
        "Phrase": phrase[:1].upper() + phrase[1:],
        "Words": words[:1].upper() + words[1:],
        "n": rng.choice([3, 4, 5, 6]),
        "big": rng.choice([10, 99, 500]),
        "prefix": re.sub(r"[^a-z]", "", module)[:3],
    }


def _plan() -> list[tuple[dict, list[tuple[str, str, str]]]]:
    rng = random.Random(SEED)
    out = []
    for module, item, items, desk in MODULES:
        words = _words(module, item, items, desk, rng)
        out.append((words, rng.sample(TEMPLATES, RULES_PER_MODULE)))
    return out


def build(tree: Path) -> None:
    """Add the generated modules to a copied fixture and register their tables."""
    pkg = tree / "newsroom"
    plan = _plan()
    for words, _ in plan:
        (pkg / f"{words['module']}.py").write_text(MODULE_CODE.format(**words))
    storage = pkg / "storage.py"
    text = storage.read_text()
    marker = '    "push_log": {},\n'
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
                    "files": [f"newsroom/{words['module']}.py"],
                }
            )
    return out
