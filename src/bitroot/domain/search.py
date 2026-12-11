"""Search and context-package types, and the identifier-aware term splitter.

The same splitter prepares text for indexing and for queries, so both sides agree on
what a "word" is: ``PaymentService.charge_card`` → payment, service, charge, card
(plus the joined forms ``paymentservice`` and ``charge_card`` for exact matches).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from bitroot.domain.git_history import CommitRef
from bitroot.domain.memory import Memory, is_rules_file
from bitroot.domain.models import ProjectRoute
from bitroot.domain.relationships import Resolution

# Letters and digits of any script (QA-6), with the combining marks that Indic, Thai,
# Hebrew and Arabic words carry; ASCII text splits exactly as before.
_MARKS = "\u0300-\u036f\u0591-\u05c7\u064b-\u065f\u0900-\u0dff\u0e00-\u0eff"
_LETTER = f"(?:[^\\W_]|[{_MARKS}])"
_TOKEN = re.compile(f"{_LETTER}+(?:_{_LETTER}+)*")
# Chinese, Japanese and Korean are written without spaces: a run such as 常に型ヒントを使う
# is one token, so both sides also get its overlapping character pairs (型ヒ, ヒン, …).
_CJK = re.compile("[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\uf900-\ufaff]+")


def cjk_pairs(text: str) -> list[str]:
    """Overlapping two-character pieces of the CJK runs in ``text``."""
    pairs: list[str] = []
    for run in _CJK.findall(text):
        if len(run) == 1:
            pairs.append(run)
        pairs.extend(run[i : i + 2] for i in range(len(run) - 1))
    return pairs


_SUBWORD = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")
_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "does", "do", "for", "from", "how",
    "i", "in", "is", "it", "of", "on", "or", "our", "the", "this", "to", "we", "what",
    "when", "where", "which", "who", "why", "with",
})  # fmt: skip
MAX_QUERY_TERMS = 16


def split_identifier(token: str) -> list[str]:
    """``getUserByID`` → get, user, by, id; ``max_retries`` → max, retries."""
    parts: list[str] = []
    for chunk in token.split("_"):
        parts.extend(m.group(0).lower() for m in _SUBWORD.finditer(chunk))
    return parts


MAX_FILE_WORDS = 4000  # distinct words kept per file; the first ones seen
_MAX_WORD_CHARS = 40  # longer tokens are hashes, base64 or minified code, not words


def file_words(text: str) -> str:
    """The distinct searchable words of a file's text, in first-seen order: tokens and
    the sub-words of compound identifiers, lowercased, minus stopwords and numbers."""
    seen: dict[str, None] = {}
    for match in _TOKEN.finditer(text):
        token = match.group(0)
        if len(token) > _MAX_WORD_CHARS:
            continue
        for word in (token.lower(), *split_identifier(token), *cjk_pairs(token)):
            if len(word) >= 2 and not word.isdigit() and word not in _STOPWORDS:
                seen.setdefault(word)
        if len(seen) >= MAX_FILE_WORDS:
            break
    return " ".join(list(seen)[:MAX_FILE_WORDS])


def index_terms(*values: str | None) -> str:
    """Searchable text: every token, plus its sub-words when it is a compound."""
    words: list[str] = []
    for value in values:
        if not value:
            continue
        for match in _TOKEN.finditer(value):
            token = match.group(0)
            words.append(token.lower())
            parts = split_identifier(token)
            if len(parts) > 1:
                words.extend(parts)
            words.extend(cjk_pairs(token))
    return " ".join(words)


def query_terms(query: str) -> list[str]:
    """Distinct lowercase search terms from free text, minus stopwords."""
    terms: list[str] = []
    for match in _TOKEN.finditer(query):
        token = match.group(0)
        candidates = [token.lower(), *split_identifier(token), *cjk_pairs(token)]
        for term in candidates:
            if term not in _STOPWORDS and term not in terms:
                terms.append(term)
    return terms[:MAX_QUERY_TERMS]


def query_units(query: str) -> list[list[str]]:
    """The query's words, each with the terms it expands to (``getUserById`` is one
    word with terms getuserbyid, get, user, id). Stopwords are dropped."""
    units: list[list[str]] = []
    for match in _TOKEN.finditer(query):
        token = match.group(0)
        terms = list(dict.fromkeys([token.lower(), *split_identifier(token), *cjk_pairs(token)]))
        terms = [t for t in terms if t not in _STOPWORDS]
        if terms and terms not in units:
            units.append(terms)
    return units


# Words that say how to work rather than what the task is about. In free text they
# match memories at random ("Never *edit* a migration") and use up the query's terms,
# so memory matching ignores them (ADR 0031). Code search keeps them.
_TASK_WORDS = frozenset({
    "add", "adds", "added", "adding", "edit", "edits", "edited", "editing",
    "change", "changes", "changed", "changing", "update", "updates", "updated",
    "updating", "make", "makes", "made", "making", "fix", "fixes", "fixed", "fixing",
    "implement", "implements", "implemented", "implementing", "create", "creates",
    "created", "creating", "use", "uses", "used", "using", "code", "file", "files",
    "repository", "repo", "function", "functions", "method", "methods", "new", "need",
    "needs", "needed", "please", "should", "must", "can", "could", "would", "will",
    "you", "your", "me", "my", "then", "so", "that", "there", "these", "those", "all",
    "any", "some", "also", "just", "into", "not", "no", "task", "tasks", "work",
    "working", "complete", "completed", "question", "questions", "ask", "judge",
    "necessary", "summary", "short", "reply", "sure", "want", "like", "help", "let",
    "able", "way", "thing", "things", "something", "currently", "now",
})  # fmt: skip
_CODE_EXTENSIONS = (
    "py|pyi|ts|tsx|js|jsx|mjs|cjs|go|rs|java|kt|rb|php|cs|c|h|cc|cpp|hpp|swift|sql|"
    "md|json|ya?ml|toml|ini|cfg|sh|css|scss|html|vue|svelte"
)
_PATH_TOKEN = re.compile(
    rf"(?<![\w/.-])(?:[\w.-]+/)*[\w-]+\.(?:{_CODE_EXTENSIONS})(?![\w/])|(?:[\w.-]+/)+[\w.-]+"
)


def mentioned_paths(text: str) -> list[str]:
    """File paths written in free text (``shopcore/orders.py``, ``api.ts``), in order."""
    found: list[str] = []
    for match in _PATH_TOKEN.finditer(text):
        path = match.group(0).strip("./").rstrip(".,:;")
        if path and path not in found:
            found.append(path)
    return found


def code_query(task: str) -> str:
    """The part of a task worth matching against code: its file paths and its words
    without generic working words ("task", "code", "change", "summary", …), which
    otherwise pull in unrelated code that happens to use them (ADR 0058). The task
    itself if nothing would be left."""
    paths = mentioned_paths(task)
    text = _PATH_TOKEN.sub(" ", task)
    kept = [
        m.group(0)
        for m in _TOKEN.finditer(text)
        if m.group(0).lower() not in _TASK_WORDS and m.group(0).lower() not in _STOPWORDS
    ]
    return " ".join([*paths, *kept]) or task


def memory_query(task: str) -> str:
    """The part of a task worth matching against memories: without file paths (they
    are matched through anchors instead) and without generic working words."""
    text = _PATH_TOKEN.sub(" ", task)
    kept = [
        m.group(0)
        for m in _TOKEN.finditer(text)
        if m.group(0).lower() not in _TASK_WORDS and m.group(0).lower() not in _STOPWORDS
    ]
    return " ".join(kept)


# Common engineering concerns, for memory matching (ADR 0036). A task often implies a
# concern without the words a team's rule uses: "remember when it happened" is about
# timestamps, "the URL comes from LAB_URL" about configuration, "reject orders with…"
# about errors. When a task shows a concern's cues, the concern's words are searched as
# well, at a discount. Deterministic and readable: a fixed table of software-engineering
# vocabulary, not tuned to any one project, and no model.
_CONCERNS: tuple[tuple[frozenset[str], str], ...] = (
    (  # time
        frozenset(
            {
                "when",
                "time",
                "times",
                "timestamp",
                "timestamps",
                "date",
                "dates",
                "day",
                "days",
                "hour",
                "hours",
                "minute",
                "minutes",
                "expire",
                "expires",
                "expiry",
                "schedule",
                "scheduled",
                "deadline",
                "ago",
                "until",
                "since",
                "happened",
                "occurred",
                "yesterday",
                "tomorrow",
                "week",
                "weekly",
                "daily",
                "nightly",
            }
        ),
        "time timestamp datetime clock now utc timezone",
    ),
    (  # configuration and secrets
        frozenset(
            {
                "config",
                "configuration",
                "configure",
                "configured",
                "setting",
                "settings",
                "environment",
                "env",
                "secret",
                "secrets",
                "credential",
                "credentials",
                "token",
                "flag",
                "toggle",
            }
        ),
        "configuration settings environment environ secret",
    ),
    (  # errors and validation
        frozenset(
            {
                "reject",
                "rejects",
                "rejected",
                "refuse",
                "refuses",
                "refused",
                "invalid",
                "validate",
                "validates",
                "validation",
                "error",
                "errors",
                "fail",
                "fails",
                "failure",
                "raise",
                "raises",
                "exception",
                "forbid",
                "forbidden",
                "deny",
                "denied",
                "disallow",
                "allowed",
                "duplicate",
                "duplicates",
                "exists",
            }
        ),
        "error errors exception raise",
    ),
    (  # identifiers
        frozenset({"id", "ids", "identifier", "identifiers", "uuid", "key", "keys"}),
        "id ids identifier uuid",
    ),
    (  # money
        frozenset(
            {
                "money",
                "price",
                "prices",
                "pricing",
                "cost",
                "costs",
                "amount",
                "amounts",
                "total",
                "totals",
                "discount",
                "discounts",
                "percent",
                "percentage",
                "refund",
                "refunds",
                "charge",
                "charges",
                "pay",
                "payment",
                "payments",
                "invoice",
                "invoices",
                "fee",
                "fees",
                "currency",
                "tax",
                "vat",
                "balance",
                "cheaper",
                "rate",
                "rates",
                "tariff",
                "fare",
                "fares",
                "salary",
                "wage",
            }
        ),
        "money amount cents pence float currency",
    ),
    (  # calls to other systems
        frozenset(
            {
                "http",
                "https",
                "url",
                "urls",
                "webhook",
                "webhooks",
                "fetch",
                "fetches",
                "download",
                "upload",
                "external",
                "third",
                "partner",
                "remote",
                "request",
                "requests",
                "post",
                "sync",
                "integration",
                "online",
                "internet",
                "server",
                "servers",
                "newer",
                "newest",
                "latest",
                "published",
                "upstream",
                "connection",
            }
        ),
        "http outbound request timeout retry external network internet offline",
    ),
    (  # logging and tracing
        frozenset(
            {
                "log",
                "logs",
                "logged",
                "logging",
                "trace",
                "traces",
                "debug",
                "monitor",
                "monitoring",
                "print",
                "metrics",
            }
        ),
        "log logging logger",
    ),
    (  # personal data
        frozenset(
            {
                "email",
                "emails",
                "phone",
                "phones",
                "name",
                "names",
                "address",
                "addresses",
                "birth",
                "password",
                "passwords",
                "personal",
                "customer",
                "customers",
                "patient",
                "patients",
                "user",
                "users",
                "details",
                "contact",
            }
        ),
        "personal pii email phone name",
    ),
    (  # deleting data
        frozenset(
            {
                "delete",
                "deletes",
                "deleted",
                "deleting",
                "deletion",
                "remove",
                "removes",
                "removed",
                "erase",
                "forget",
                "forgotten",
                "purge",
                "drop",
                "wipe",
            }
        ),
        "delete deleted deletion remove",
    ),
    (  # access control
        frozenset(
            {
                "admin",
                "admins",
                "staff",
                "role",
                "roles",
                "permission",
                "permissions",
                "access",
                "authorised",
                "authorized",
                "owner",
                "owners",
                "only",
            }
        ),
        "permission permissions role access",
    ),
    (  # stored data and its shape
        frozenset(
            {
                "field",
                "fields",
                "column",
                "columns",
                "schema",
                "table",
                "tables",
                "migration",
                "migrations",
                "model",
                "models",
                "store",
                "stores",
                "stored",
                "save",
                "saves",
                "persist",
                "database",
                "db",
            }
        ),
        "schema migration table stored",
    ),
    (  # messages to people
        frozenset(
            {
                "notify",
                "notification",
                "notifications",
                "message",
                "messages",
                "text",
                "sms",
                "remind",
                "reminder",
                "reminders",
                "send",
                "sends",
                "alert",
                "alerts",
            }
        ),
        "message notification send",
    ),
    (  # things that happen at the same time (ADR 0067)
        frozenset(
            {
                "concurrent",
                "concurrently",
                "simultaneous",
                "simultaneously",
                "parallel",
                "race",
                "both",
                "together",
                "twice",
                "oversell",
                "overselling",
                "overbook",
                "overbooking",
                "double",
            }
        ),
        "transaction concurrent lock atomic race",
    ),
    (  # input typed or sent by people (ADR 0067)
        frozenset(
            {
                "enter",
                "enters",
                "entered",
                "type",
                "typed",
                "types",
                "input",
                "inputs",
                "form",
                "forms",
                "submit",
                "submits",
                "submitted",
                "field",
                "fields",
                "website",
                "upload",
                "uploads",
            }
        ),
        "input inputs validate checked cleaned form forms sanitise",
    ),
)
_ENV_NAME = re.compile(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b")  # LAB_WEBHOOK_URL
_TIME_FIELD = re.compile(r"\b[a-z]+_(?:at|on|date|time)\b")  # cancelled_at
_ID_FIELD = re.compile(r"\b[a-z]+_ids?\b")  # patient_id
_MONEY_FIGURE = re.compile(r"\d\s*%|[£$€¥₹]\s*\d")  # "10% off", "£5"


def concern_queries(task: str) -> list[str]:
    """One query per engineering concern ``task`` implies (see ``_CONCERNS``), for
    discounted memory searches; empty when it implies none."""
    text = _PATH_TOKEN.sub(" ", task)
    words = {w.lower() for w in re.findall(r"[A-Za-z]+", text)}
    words |= {w.lower() for m in _TOKEN.finditer(text) for w in split_identifier(m.group(0))}
    found: list[str] = []
    for cues, expansion in _CONCERNS:
        if words & cues:
            found.append(expansion)
    if _ENV_NAME.search(text):
        found.append(_CONCERNS[1][1])
    if _TIME_FIELD.search(text):
        found.append(_CONCERNS[0][1])
    if _ID_FIELD.search(text):
        found.append(_CONCERNS[3][1])
    if _MONEY_FIGURE.search(task):
        found.append(_CONCERNS[4][1])
    return list(dict.fromkeys(found))


# ADR 0041: rules about changes in general ("process rules") rather than one module.
# A rule is one when it has no anchor, or every anchor is a file about how the project
# is built and changed rather than what it does. Their rank orders them in a briefing.
_TEST_SETUP = re.compile(
    r"(^|/)(conftest\.py|pytest\.ini|(jest|vitest|playwright)\.config\.[a-z]+)$", re.I
)
_CHANGELOG = re.compile(
    r"(^|/)(changelog|changes|history|news|release[-_]?notes)(\.[a-z]+)?$", re.I
)
_BUILD = re.compile(
    r"(^|/)(makefile|justfile|noxfile\.py|tox\.ini|pyproject\.toml|setup\.cfg|package\.json"
    r"|dockerfile|taskfile\.ya?ml|\.pre-commit-config\.ya?ml|contributing\.md|codeowners)$"
    r"|^\.github/workflows/|^\.gitlab-ci\.ya?ml$|^\.circleci/",
    re.I,
)
# ADR 0048: agents' rules files. A section imported from one and anchored to nothing
# else (it names no project file) is about how the project is changed, like a rule with
# no anchor.
UNANCHORED_PROCESS_RANK = 3


def process_rank(paths: Sequence[str]) -> int | None:
    """0 test setup, 1 changelog, 2 build or CI, 3 no anchor or only agents' rules files;
    None for a rule anchored to product code (any file that is none of these)."""
    paths = [p for p in paths if not is_rules_file(p)]
    if not paths:
        return UNANCHORED_PROCESS_RANK
    ranks = []
    for path in paths:
        for rank, pattern in enumerate((_TEST_SETUP, _CHANGELOG, _BUILD)):
            if pattern.search(path):
                ranks.append(rank)
                break
        else:
            return None
    return min(ranks)


_STEM_PREFIX = 5  # porter stems share at least this much: authentication ~ authenticate


def route_matches(
    units: list[list[str]], routes: list[ProjectRoute], limit: int
) -> list[ProjectRoute]:
    """Routes whose path or handler shares words with the task, best first.

    Words are compared like search highlights (shared 5-letter stem), so "subscription"
    finds ``/subscriptions``. A word that matches more than half of a project's routes
    (``api``, ``v1``) says nothing about which one is meant and is ignored.
    """
    if limit <= 0 or not routes or not units:
        return []

    def words(r: ProjectRoute) -> list[str]:
        found: list[str] = []
        for token in _TOKEN.finditer(f"{r.route} {r.handler or ''}"):
            found.extend(dict.fromkeys([token.group(0).lower(), *split_identifier(token.group(0))]))
        return found

    route_words = [words(r) for r in routes]
    scored: list[tuple[int, int, ProjectRoute]] = []
    useful = [
        unit
        for unit in units
        if len(routes) < 4
        or sum(covered_units([unit], w) > 0 for w in route_words) * 2 <= len(routes)
    ]
    for i, (route, w) in enumerate(zip(routes, route_words, strict=True)):
        score = covered_units(useful, w)
        if score:
            scored.append((-score, i, route))
    return [r for _, _, r in sorted(scored)[:limit]]


def covered_units(units: list[list[str]], matched: list[str]) -> int:
    """How many query words a hit matched, judged from the words it highlighted."""

    def covers(term: str, word: str) -> bool:
        if len(term) < 3:
            return word == term
        return word.startswith(term[:_STEM_PREFIX])

    return sum(any(covers(t, w) for t in unit for w in matched) for unit in units)


def task_terms_matched(units: list[list[str]], matched: list[str]) -> frozenset[str]:
    """The query terms a hit matched, each highlighted word named by the term it
    stands for (exact first, then by stem): rules that differ only in their own
    words ("service61", "service83") match the same terms of the task."""
    terms = [t for unit in units for t in unit]
    found: set[str] = set()
    for word in (w.lower() for w in matched):
        if word in terms:
            found.add(word)
            continue
        for term in terms:
            stem = term[:_STEM_PREFIX] if len(term) >= 3 else None
            if stem and word.startswith(stem):
                found.add(term)
                break
        else:
            found.add(word)
    return frozenset(found)


class ResultKind(StrEnum):
    SYMBOL = "symbol"
    FILE = "file"
    MEMORY = "memory"


@dataclass(frozen=True, slots=True)
class SearchHit:
    kind: ResultKind
    ref: str  # stable identity: path::qualified@line, path, or memory id
    score: float  # higher is better; comparable only within one search
    title: str  # qualified symbol name, file path, or memory title
    path: str | None = None
    start_line: int | None = None
    end_line: int | None = None
    symbol_kind: str | None = None
    signature: str | None = None
    doc: str | None = None
    language: str | None = None
    memory: Memory | None = None
    matched: list[str] = field(default_factory=list)  # words the query matched
    adjustments: list[str] = field(default_factory=list)  # ranking factors applied


@dataclass(frozen=True, slots=True)
class SearchResults:
    query: str
    terms: list[str]
    hits: list[SearchHit]


@dataclass(frozen=True, slots=True)
class ContextMemory:
    memory: Memory
    reason: str  # "matched the task" or "anchored to <path::symbol>"


@dataclass(frozen=True, slots=True)
class ContextRelated:
    """Code connected to the relevant code through the relationship graph."""

    path: str
    symbol: str | None
    reason: str  # e.g. "tests PaymentService.charge: calls (resolved, import_binding)"
    resolution: Resolution  # weakest link on the way: inferred links are labelled
    is_test: bool = False

    @property
    def label(self) -> str:
        return f"{self.path}::{self.symbol}" if self.symbol else self.path


@dataclass(frozen=True, slots=True)
class FileChanges:
    """The latest commits that touched a file in the package (ADR 0019)."""

    path: str
    commits: list[CommitRef]


@dataclass(frozen=True, slots=True)
class ContextPackage:
    """What an agent should know before working on a task, from the stored index.

    Pointers (paths, line ranges, signatures) rather than file contents: the agent
    reads only what it needs, instead of exploring the repository.
    """

    task: str
    project_name: str
    root_path: str
    generated_at: datetime
    indexed_at: datetime | None
    memories: list[ContextMemory]
    code: list[SearchHit]
    files: list[SearchHit]
    related: list[ContextRelated] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    query_id: str | None = None  # id in the context history, for rating (None: not recorded)
    routes: list[ProjectRoute] = field(default_factory=list)  # HTTP endpoints the task names
    recent_changes: list[FileChanges] = field(default_factory=list)  # git, for the top files
