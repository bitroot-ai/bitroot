"""What kinds of change a rule applies to, and which kinds a task involves (ADR 0047).

A rule's **scope** is one of:

- every change ("New behaviour ships with a test"): a rule about how the project is
  changed (no anchor, or anchored only to test setup, the changelog, build or CI files;
  see ``search.process_rank``) whose title names no kind of change;
- one or more kinds of change ("Database changes need a new migration", "API responses
  only ever gain fields"): the title names them. It applies when a task involves all
  of them;
- code (everything else): ranked by text and anchors as before.

A team can set the scope with the tags ``scope:every`` or ``scope:<kind>``
(``bitroot memory add --scope``); otherwise it is read from the title.

The kinds and their words are a fixed table of general software-engineering vocabulary,
not tuned to any one project: deterministic and readable, and no model (ADR 0046).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum

from bitroot.domain.memory import is_rules_file
from bitroot.domain.search import mentioned_paths, process_rank

SCOPE_TAG_PREFIX = "scope:"
EVERY = "every"


class ChangeKind(StrEnum):
    DATABASE = "database"
    DEPENDENCIES = "dependencies"
    API = "api"
    TEXT = "text"  # text people read: pages, emails, messages, translations
    UI = "ui"
    MOBILE = "mobile"
    CONTAINERS = "containers"
    CI = "ci"
    INFRASTRUCTURE = "infrastructure"
    DOCS = "docs"

    @property
    def label(self) -> str:
        return _LABELS[self]


_LABELS = {
    ChangeKind.DATABASE: "database",
    ChangeKind.DEPENDENCIES: "dependency",
    ChangeKind.API: "API",
    ChangeKind.TEXT: "user-facing text",
    ChangeKind.UI: "user interface",
    ChangeKind.MOBILE: "mobile app",
    ChangeKind.CONTAINERS: "container",
    ChangeKind.CI: "CI",
    ChangeKind.INFRASTRUCTURE: "infrastructure",
    ChangeKind.DOCS: "documentation",
}


@dataclass(frozen=True, slots=True)
class _Vocabulary:
    rule: frozenset[str]  # words in a rule's title that say it is about this kind
    task: frozenset[str]  # words in a task that say the change is of this kind
    paths: re.Pattern[str] | None  # files whose change is of this kind


def _words(text: str) -> frozenset[str]:
    return frozenset(text.split())


_LANGUAGES = _words(
    "english welsh irish gaelic french spanish german italian portuguese dutch polish "
    "swedish danish norwegian finnish greek turkish arabic hebrew hindi urdu bengali "
    "chinese mandarin cantonese japanese korean russian ukrainian"
)
_DATABASE = _words(
    "database databases schema schemas migration migrations column columns table tables"
)
_DEPENDENCIES = _words(
    "dependency dependencies package packages library libraries third-party lockfile sdk"
)
# Not "route" or "rest": delivery routes and "at rest" are not APIs.
_API = _words("api apis endpoint endpoints webhook webhooks graphql")
_TRANSLATION = _words(
    "translation translations translated translate localisation "
    "localization localise localize localised localized locale locales i18n l10n wording "
    "user-facing customer-facing"
)
_UI = _words("ui css frontend front-end component components stylesheet stylesheets")
_MOBILE = _words("mobile ios android")
_CONTAINERS = _words("docker dockerfile container containers kubernetes helm")
# Not "workflow": "## Workflow" in a rules file is about how the team works, not CI.
_CI = _words("ci pipeline pipelines")
_INFRA = _words("terraform infrastructure infra")
_DOCS = _words("documentation docs readme")

VOCABULARY: dict[ChangeKind, _Vocabulary] = {
    ChangeKind.DATABASE: _Vocabulary(
        _DATABASE,
        _DATABASE
        | _words(
            "field fields store stores stored storing save saves saved persist persisted "
            "keep kept required optional nullable unique rename renamed"
        ),
        re.compile(r"(^|/)(migrations?|alembic)/|(^|/)(models|schema)\.[a-z]+$|\.sql$", re.I),
    ),
    ChangeKind.DEPENDENCIES: _Vocabulary(
        _DEPENDENCIES,
        _DEPENDENCIES | _words("upgrade upgrades install vendor"),
        None,  # every task touches code that imports packages; only its words count
    ),
    ChangeKind.API: _Vocabulary(
        _API,
        _API | _words("http json"),
        re.compile(r"(^|/)(api|apis|routes|endpoints|urls)(\.[a-z]+|/)|openapi", re.I),
    ),
    ChangeKind.TEXT: _Vocabulary(
        _TRANSLATION,
        _TRANSLATION
        | _LANGUAGES
        | _words(
            "language languages email emails page pages screen screens message messages "
            "notification notifications sms label labels"
        ),
        re.compile(r"(^|/)(i18n|l10n|locales?|translations|templates)(\.[a-z]+|/)", re.I),
    ),
    ChangeKind.UI: _Vocabulary(
        _UI,
        _UI | _words("button buttons form forms layout style styles colour color"),
        re.compile(r"\.(css|scss|tsx|jsx|vue|svelte)$", re.I),
    ),
    ChangeKind.MOBILE: _Vocabulary(_MOBILE, _MOBILE | _words("iphone ipad"), None),
    ChangeKind.CONTAINERS: _Vocabulary(
        _CONTAINERS, _CONTAINERS, re.compile(r"(^|/)(dockerfile|docker-compose\.ya?ml)$", re.I)
    ),
    ChangeKind.CI: _Vocabulary(
        _CI, _CI, re.compile(r"^\.github/workflows/|^\.gitlab-ci\.ya?ml$", re.I)
    ),
    ChangeKind.INFRASTRUCTURE: _Vocabulary(_INFRA, _INFRA, re.compile(r"\.tf$", re.I)),
    ChangeKind.DOCS: _Vocabulary(
        _DOCS, _DOCS | _words("document"), re.compile(r"(^|/)(docs/|readme)", re.I)
    ),
}

_WORD = re.compile(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*")
_CODE = re.compile(r"[./_()\[\]=:<>]")  # depot.api, api.py, t(), user_id: code, not prose


def _text_words(text: str) -> set[str]:
    """Prose words, lower-case; names in code and paths ("must not import depot.api")
    say nothing about the kind of change."""
    prose = [t for t in text.split() if not _CODE.search(t.strip(".,;:!?\"'"))]
    words = {w.lower() for w in _WORD.findall(" ".join(prose))}
    for word in list(words):
        if "-" in word:
            words.update(word.split("-"))
    return words


@dataclass(frozen=True, slots=True)
class RuleScope:
    """``every``: applies to every change; ``kinds``: to changes of all these kinds;
    neither: to the code it is about (ranked as before)."""

    every: bool = False
    kinds: frozenset[ChangeKind] = frozenset()

    @property
    def by_code(self) -> bool:
        return not self.every and not self.kinds

    def applies_to(self, task_kinds: Iterable[ChangeKind]) -> bool:
        return bool(self.kinds) and self.kinds <= set(task_kinds)

    def describe(self) -> str:
        if self.every:
            return "changes in general"
        return " and ".join(k.label for k in sorted(self.kinds)) + " changes"


def kinds_in_title(title: str) -> frozenset[ChangeKind]:
    words = _text_words(title)
    return frozenset(kind for kind, vocab in VOCABULARY.items() if words & vocab.rule)


def tagged_scope(tags: Sequence[str]) -> RuleScope | None:
    """The scope a team set with ``scope:…`` tags, or None when there are none."""
    values = [t[len(SCOPE_TAG_PREFIX) :] for t in tags if t.startswith(SCOPE_TAG_PREFIX)]
    if not values:
        return None
    if EVERY in values:
        return RuleScope(every=True)
    kinds = frozenset(ChangeKind(v) for v in values if v in ChangeKind.__members__.values())
    return RuleScope(kinds=kinds)


def rule_scope(title: str, tags: Sequence[str], about_changes: bool) -> RuleScope:
    """A rule's scope. ``about_changes``: anchored nowhere, or only to files about how
    the project is changed (``search.process_rank`` is not None)."""
    tagged = tagged_scope(tags)
    if tagged is not None:
        return tagged
    kinds = kinds_in_title(title)
    if kinds:
        return RuleScope(kinds=kinds)
    return RuleScope(every=about_changes)


# How changes are made, in general software-engineering words (ADR 0048). Left out
# because they also mean other things: build ("build widgets with make_widget()"),
# release, branch (an office), typing ("typing mistakes"), format (a date format),
# merge (duplicates), coverage (insurance).
_PROCESS_WORDS = _words(
    "test tests testing tested changelog commit commits committing pull request requests "
    "pr prs review reviews reviewed reviewer reviewers lint linter linting formatter "
    "style mypy type-checked docstring docstrings ci pre-commit hints"
)


def talks_about_changes(title: str, body: str) -> bool:
    """Whether a rule's words are about how changes are made (tests, the changelog,
    commits, review, lint, formatting, type hints, CI). Decides whether a section of a
    rules file that names no project file is a rule about every change (ADR 0048).
    Naming the changelog, test setup, or a build or CI file counts too."""
    text = f"{title} {body}"
    if _text_words(text) & _PROCESS_WORDS:
        return True
    named = [p for p in mentioned_paths(text) if not is_rules_file(p)]
    return any(process_rank([p]) is not None for p in named)


def task_kinds(task: str, paths: Sequence[str]) -> frozenset[ChangeKind]:
    """The kinds of change a task involves: from its words, and from the files it names
    or its code search finds first (``paths``)."""
    words = _text_words(task)
    found = set()
    for kind, vocab in VOCABULARY.items():
        if words & vocab.task or (vocab.paths and any(vocab.paths.search(p) for p in paths)):
            found.add(kind)
    return frozenset(found)


def scope_tags(values: Iterable[str]) -> list[str]:
    """Tags for ``memory add --scope``; refuses unknown kinds."""
    tags = []
    for value in values:
        value = value.strip().lower()
        if value != EVERY and value not in ChangeKind.__members__.values():
            known = ", ".join([EVERY, *(k.value for k in ChangeKind)])
            raise ValueError(f"unknown scope '{value}'; use one of: {known}")
        tags.append(SCOPE_TAG_PREFIX + value)
    return tags
