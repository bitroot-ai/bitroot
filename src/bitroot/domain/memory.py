"""Engineering memory: durable knowledge about a project, with provenance.

A memory is a statement someone (a human, an agent or BitRoot itself) recorded about
a project — a decision, a constraint, a bug and its fix. Memories are never silently
changed or deleted: corrections supersede, mistakes are retracted, and every change
is appended to the memory's event log.

Memories may be *anchored* to files or symbols. Anchors capture the content hash of
what they point at, so BitRoot can tell when the code a memory describes has changed
or disappeared and flag the memory for review. Freshness is derived on read from the
current index; it is never stored, so it cannot itself go stale.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class MemoryKind(StrEnum):
    DECISION = "decision"  # an architectural or technical choice and its rationale
    CONSTRAINT = "constraint"  # a limit the code must respect (performance, compliance…)
    CONVENTION = "convention"  # how things are done in this project
    BUG = "bug"  # a known defect or pitfall
    FIX = "fix"  # how a problem was resolved
    INSTRUCTION = "instruction"  # guidance for humans/agents working on the project
    NOTE = "note"  # anything else worth remembering


class MemoryStatus(StrEnum):
    ACTIVE = "active"
    SUPERSEDED = "superseded"  # replaced by a newer memory (see superseded_by)
    RETRACTED = "retracted"  # withdrawn as wrong or no longer relevant


class SourceType(StrEnum):
    HUMAN = "human"
    AGENT = "agent"  # an AI agent recorded it
    SYSTEM = "system"  # BitRoot derived it automatically


class Confidence(StrEnum):
    """How much a memory can be trusted. Ordered, not a probability."""

    VERIFIED = "verified"  # a human has confirmed it
    ASSERTED = "asserted"  # stated by its source, not independently checked
    INFERRED = "inferred"  # derived automatically; never treat as fact


DEFAULT_CONFIDENCE: dict[SourceType, Confidence] = {
    SourceType.HUMAN: Confidence.VERIFIED,
    SourceType.AGENT: Confidence.ASSERTED,
    SourceType.SYSTEM: Confidence.INFERRED,
}


_TRUST = {Confidence.INFERRED: 0, Confidence.ASSERTED: 1, Confidence.VERIFIED: 2}


def capped_confidence(source: SourceType, claimed: Confidence | None) -> Confidence:
    """The confidence a new memory gets: the source's default unless it claims less.
    Only a person's memory can enter as verified; an agent's or BitRoot's may claim at
    most ``asserted`` (imported written rules are), so nothing becomes verified
    without a person."""
    if claimed is None:
        return DEFAULT_CONFIDENCE[source]
    ceiling = Confidence.VERIFIED if source is SourceType.HUMAN else Confidence.ASSERTED
    return claimed if _TRUST[claimed] <= _TRUST[ceiling] else ceiling


@dataclass(frozen=True, slots=True)
class Provenance:
    source_type: SourceType
    author: str  # person, agent name ("claude-code") or "bitroot"
    source_ref: str | None = None  # commit, PR, issue URL, session id…


class EvidenceKind(StrEnum):
    """What a piece of evidence points at (ADR 0062)."""

    COMMIT = "commit"  # a git commit hash
    FILE = "file"  # a path in the project
    TEST = "test"  # a test file, optionally PATH::test_name
    ADR = "adr"  # a decision record's path in the project
    SESSION = "session"  # an agent session id
    ISSUE = "issue"  # an issue or PR, by number or reference
    URL = "url"  # an http(s) link


PATH_EVIDENCE = frozenset({EvidenceKind.FILE, EvidenceKind.TEST, EvidenceKind.ADR})
MAX_EVIDENCE = 20
MAX_EVIDENCE_REF = 500


@dataclass(frozen=True, slots=True)
class Evidence:
    """Why a memory is believed: a commit, a file, a test, a decision record…

    ``content_hash`` is the file's hash when it was noted (path kinds only);
    ``noted_at`` is when it was attached. Both are None in a request."""

    kind: EvidenceKind
    ref: str
    content_hash: str | None = None
    noted_at: datetime | None = None

    @property
    def path(self) -> str | None:
        """The project path a file, test or ADR reference points at."""
        if self.kind not in PATH_EVIDENCE:
            return None
        return self.ref.split("::", 1)[0]


_COMMIT = re.compile(r"[0-9a-f]{7,40}")
_URL = re.compile(r"https?://[^\s]+")


def checked_evidence(kind: EvidenceKind, ref: str) -> Evidence:
    """``ref`` normalised for ``kind``, or InvalidInputError saying what is wrong.

    Path kinds are checked here only for shape (relative, inside the project); the
    service checks that the file exists."""
    from bitroot.domain.errors import InvalidInputError

    value = ref.strip()
    if not value or "\n" in value:
        raise InvalidInputError(f"{kind.value} evidence needs a one-line reference")
    if len(value) > MAX_EVIDENCE_REF:
        raise InvalidInputError(f"Evidence references are at most {MAX_EVIDENCE_REF} characters")
    found = secret_in(value)
    if found:
        raise InvalidInputError(f"This evidence appears to contain {found}")
    if kind is EvidenceKind.COMMIT:
        value = value.lower()
        if not _COMMIT.fullmatch(value):
            raise InvalidInputError(f"'{value}' is not a commit hash (7 to 40 hex digits)")
    elif kind is EvidenceKind.URL:
        if not _URL.fullmatch(value):
            raise InvalidInputError(f"'{value}' is not an http(s) URL")
    elif kind in PATH_EVIDENCE:
        path, _, name = value.partition("::")
        path = path.replace("\\", "/").removeprefix("./")
        outside = not path or path.startswith("/") or ".." in path.split("/")
        if outside or (name and kind is not EvidenceKind.TEST):
            raise InvalidInputError(
                f"{kind.value} evidence must be a path inside the project, relative to its "
                "root" + (" (PATH or PATH::test_name)" if kind is EvidenceKind.TEST else "")
            )
        value = f"{path}::{name}" if name else path
    return Evidence(kind, value)


def parse_evidence(text: str) -> Evidence:
    """``KIND:REF``, e.g. ``commit:3f2a9c1`` or ``test:tests/test_a.py::test_b``."""
    from bitroot.domain.errors import InvalidInputError

    kind, sep, ref = text.strip().partition(":")
    try:
        parsed = EvidenceKind(kind.strip().lower())
    except ValueError:
        parsed = None
    if not sep or parsed is None:
        kinds = ", ".join(k.value for k in EvidenceKind)
        raise InvalidInputError(f"Evidence is KIND:REF with KIND one of {kinds}; got '{text}'")
    return checked_evidence(parsed, ref)


@dataclass(frozen=True, slots=True)
class Anchor:
    """Ties a memory to a file, or to a symbol inside it, at a known content state."""

    path: str  # POSIX, relative to the project root
    symbol: str | None  # qualified name within the file, e.g. "Service.run"
    file_hash: str  # file content hash when anchored / last verified
    symbol_hash: str | None  # symbol source hash when anchored / last verified

    @property
    def label(self) -> str:
        return f"{self.path}::{self.symbol}" if self.symbol else self.path


class FreshnessIssue(StrEnum):
    ANCHOR_CHANGED = "anchor_changed"  # the anchored code changed since verification
    ANCHOR_MISSING = "anchor_missing"  # the anchored file or symbol no longer exists
    AGED = "aged"  # not verified for longer than the review interval


@dataclass(frozen=True, slots=True)
class FreshnessFinding:
    issue: FreshnessIssue
    detail: str
    anchor: str | None = None  # Anchor.label the finding is about


@dataclass(frozen=True, slots=True)
class Freshness:
    """Derived on read from the current index. Empty findings = fresh."""

    findings: list[FreshnessFinding] = field(default_factory=list)
    checked_at: datetime | None = None

    @property
    def needs_review(self) -> bool:
        return bool(self.findings)


# A team marks the rules whose break does real harm (security, data integrity, a legal
# or product promise) with this tag; the briefing never drops them for room (ADR 0043).
HIGH_SEVERITY_TAG = "severity:high"
IMPORTED_TAG = "imported"  # memories made by `bitroot memory import` (ADR 0021)


@dataclass(frozen=True, slots=True)
class Memory:
    id: str
    project_id: str
    kind: MemoryKind
    title: str
    body: str
    status: MemoryStatus
    confidence: Confidence
    provenance: Provenance
    created_at: datetime
    updated_at: datetime
    last_verified_at: datetime | None
    tags: list[str] = field(default_factory=list)
    anchors: list[Anchor] = field(default_factory=list)
    superseded_by: str | None = None
    evidence: list[Evidence] = field(default_factory=list)
    freshness: Freshness | None = None  # filled in by the service when read

    @property
    def high_severity(self) -> bool:
        return HIGH_SEVERITY_TAG in self.tags


class MemoryAction(StrEnum):
    CREATED = "created"
    VERIFIED = "verified"
    SUPERSEDED = "superseded"
    RETRACTED = "retracted"


@dataclass(frozen=True, slots=True)
class MemoryEvent:
    """Append-only history of a memory."""

    memory_id: str
    action: MemoryAction
    actor: str
    at: datetime
    detail: str | None = None


@dataclass(frozen=True, slots=True)
class MemoryDetail:
    memory: Memory
    events: list[MemoryEvent]


# -- suggestions -------------------------------------------------------------------------
# An agent's memory is a suggestion until a person approves it (ADR 0034), unless the
# project's policy lets that kind be recorded directly. Suggestions never take part in
# search, briefings or retrieval.


class SuggestionStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class RecordingMode(StrEnum):
    REVIEW = "review"  # a person approves each suggestion (default)
    RECORD = "record"  # recorded at once, still labelled as the agent's and asserted


ALL_KINDS = "*"


@dataclass(frozen=True, slots=True)
class SuggestedAnchor:
    path: str  # POSIX, relative to the project root
    symbol: str | None = None

    @property
    def label(self) -> str:
        return f"{self.path}::{self.symbol}" if self.symbol else self.path


@dataclass(frozen=True, slots=True)
class MemorySuggestion:
    id: str
    project_id: str
    kind: MemoryKind
    title: str
    body: str
    provenance: Provenance
    status: SuggestionStatus
    suggested_at: datetime
    tags: list[str] = field(default_factory=list)
    anchors: list[SuggestedAnchor] = field(default_factory=list)
    supersedes: str | None = None
    decided_at: datetime | None = None
    decided_by: str | None = None
    decision_note: str | None = None
    memory_id: str | None = None  # set when approved
    evidence: list[Evidence] = field(default_factory=list)  # kind and ref only


@dataclass(frozen=True, slots=True)
class MemoryPolicy:
    """Recording mode per memory kind; kinds not listed follow ``default``."""

    default: RecordingMode = RecordingMode.REVIEW
    kinds: dict[MemoryKind, RecordingMode] = field(default_factory=dict)

    def mode(self, kind: MemoryKind) -> RecordingMode:
        return self.kinds.get(kind, self.default)


# -- possible conflicts --------------------------------------------------------------------
# Whether two memories actually contradict each other needs understanding BitRoot does
# not claim. It flags only what it can determine: guidance attached to the same code, and
# near-identical titles. Each is a prompt to compare the two, never a verdict.

NORMATIVE_KINDS = frozenset(
    {MemoryKind.DECISION, MemoryKind.CONSTRAINT, MemoryKind.CONVENTION, MemoryKind.INSTRUCTION}
)
SIMILAR_TITLE = 0.6  # word-set Jaccard similarity at or above which titles look alike
# Words of 3+ letters (any script) and numbers of any length: "Rule 42" and "Rule 102"
# differ by their numbers (QA-7).
_TITLE_WORD = re.compile(r"[^\W\d_]{3,}|\d+")
# Imported titles start with their file ("CLAUDE.md: Payments"); every rule from one
# file shares it, so it says nothing about whether two rules are alike.
_TITLE_SOURCE = re.compile(r"^[\w./-]+\.(?:md|mdc|txt)\s*:\s*", re.I)
_TITLE_STOPWORDS = frozenset({"the", "and", "for", "with", "not", "use", "should", "must"})


class OverlapKind(StrEnum):
    SAME_CODE = "same_code"  # two pieces of guidance anchored to the same code
    SIMILAR_TITLE = "similar_title"  # possibly the same knowledge recorded twice
    IDENTICAL = "identical"  # the same kind, title and body: recorded twice


@dataclass(frozen=True, slots=True)
class MemoryOverlap:
    kind: OverlapKind
    first: str  # memory id (the older one)
    second: str  # memory id
    detail: str


def _title_words(title: str) -> set[str]:
    words = _TITLE_WORD.findall(_TITLE_SOURCE.sub("", title.lower()))
    return {w for w in words if w not in _TITLE_STOPWORDS}


_RULES_FILE = re.compile(
    r"(^|/)(agents|claude|gemini)\.md$|(^|/)\.(cursorrules|windsurfrules)$"
    r"|(^|/)\.github/copilot-instructions\.md$|(^|/)\.cursor/rules/",
    re.I,
)


def is_rules_file(path: str) -> bool:
    """An agents' rules file (CLAUDE.md, AGENTS.md, .cursor/rules/…): instructions, not
    code a task is about (ADR 0048)."""
    return bool(_RULES_FILE.search(path))


# -- a rule's body as agents are given it (ADR 0051) ---------------------------------

IMPORT_REF_PREFIX = "import:"  # source_ref of an imported section: import:<path>#<key>
BODY_CHARS = 240  # a briefed rule's body, before it is shortened
BODY_SLACK = 120  # how far past BODY_CHARS a body may run to end on a whole sentence

# A sentence ends at . ! or ? (and any closing quote, bracket or markdown emphasis)
# before a space. A list item starts at "- ", "* ", "• ", "1. " or "1) " after a space.
_SENTENCE_END = re.compile(r"[.!?][\"'\u201d\u2019)\]*_`]*(?=\s)")
_ITEM_START = re.compile(r"\s(?:[-*•]|\d{1,2}[.)])\s")
_NOT_AN_END = re.compile(r"(?:\d{1,2}[.)]|e\.g\.|i\.e\.|vs\.|cf\.|etc\.)$", re.I)


def _cut_points(text: str) -> list[int]:
    """Offsets where ``text`` may be cut without splitting a sentence or a list item."""
    points = set()
    for match in _SENTENCE_END.finditer(text):
        word = text[: match.start() + 1].rsplit(" ", 1)[-1].lstrip("(*_`\"'")
        if not _NOT_AN_END.fullmatch(word):  # "1." starts an item; "e.g." goes on
            points.add(match.end())
    points.update(match.start() for match in _ITEM_START.finditer(text))
    return sorted(points)


def rule_body(memory: Memory, limit: int = BODY_CHARS) -> str:
    """The body on one line, never cut mid-sentence (ADR 0051).

    A body longer than ``limit`` ends at the last sentence or list item that fits; when
    the first one runs past it, at that one if it ends within ``BODY_SLACK``; only
    when neither exists, at a word, with "…". A shortened imported rule names the file
    holding the rest, which the agent can read."""
    text = " ".join(memory.body.split())
    if len(text) <= limit:
        return text
    points = _cut_points(text)
    inside = [p for p in points if limit * 0.4 <= p <= limit]
    beyond = [p for p in points if limit < p <= limit + BODY_SLACK]
    if inside or beyond:
        short = text[: (inside[-1] if inside else beyond[0])].rstrip(" :;,—-")
    else:
        short = text[:limit].rsplit(" ", 1)[0].rstrip(" :;,—-") + "…"
    ref = memory.provenance.source_ref or ""
    if ref.startswith(IMPORT_REF_PREFIX):
        return f"{short} (more in {ref[len(IMPORT_REF_PREFIX) :].split('#')[0]})"
    return short if short.endswith("…") else f"{short} …"


def _code_anchors(memory: Memory) -> list[Anchor]:
    """Anchors to code: every section imported from a rules file points at that file,
    which says nothing about what the section is about (ADR 0048)."""
    return [a for a in memory.anchors if not (a.path and is_rules_file(a.path))]


def _shared_anchor(a: Memory, b: Memory) -> str | None:
    for x in _code_anchors(a):
        for y in _code_anchors(b):
            if x.path != y.path:
                continue
            if x.symbol == y.symbol or x.symbol is None or y.symbol is None:
                return x.label if x.symbol else y.label
    return None


def _identical(a: Memory, b: Memory) -> bool:
    return (a.kind, " ".join(a.title.split()).lower(), a.body.strip()) == (
        b.kind,
        " ".join(b.title.split()).lower(),
        b.body.strip(),
    )


def possible_contradictions(memories: list[Memory]) -> list[MemoryOverlap]:
    """The overlaps strong enough to mark in a briefing (ADR 0045): two pieces of
    guidance about the same subject, either on the same symbol or with near-identical
    titles about the same file (or no file). Two rules that merely share a file usually
    agree, and alike titles about different files are usually parallel rules ("X.py is
    reviewed on Thursdays"), so both are left to `bitroot memory overlaps`."""
    by_id = {m.id: m for m in memories}
    out = []
    for overlap in find_overlaps(memories):
        if overlap.kind is OverlapKind.IDENTICAL:
            continue  # the same rule twice does not contradict itself
        a, b = by_id[overlap.first], by_id[overlap.second]
        if a.kind not in NORMATIVE_KINDS or b.kind not in NORMATIVE_KINDS:
            continue
        if _same_symbol(a, b) or (_alike(a, b) and _same_subject(a, b)):
            out.append(overlap)
    return out


def _same_subject(a: Memory, b: Memory) -> bool:
    xs, ys = _code_anchors(a), _code_anchors(b)
    if not xs or not ys:
        return True
    return bool({x.path for x in xs} & {y.path for y in ys})


def _alike(a: Memory, b: Memory) -> bool:
    wa, wb = _title_words(a.title), _title_words(b.title)
    return len(wa) >= 2 and len(wb) >= 2 and len(wa & wb) / len(wa | wb) >= SIMILAR_TITLE


def _same_symbol(a: Memory, b: Memory) -> bool:
    return any(
        x.path == y.path and x.symbol is not None and x.symbol == y.symbol
        for x in a.anchors
        for y in b.anchors
    )


def find_overlaps(memories: list[Memory]) -> list[MemoryOverlap]:
    """Pairs of active memories worth comparing, oldest first within each pair."""
    active = sorted(
        (m for m in memories if m.status is MemoryStatus.ACTIVE),
        key=lambda m: (m.created_at, m.id),
    )
    words = {m.id: _title_words(m.title) for m in active}
    found: list[MemoryOverlap] = []
    for i, a in enumerate(active):
        for b in active[i + 1 :]:
            if _identical(a, b):
                found.append(
                    MemoryOverlap(OverlapKind.IDENTICAL, a.id, b.id, "same kind, title and body")
                )
                continue
            if a.kind in NORMATIVE_KINDS and b.kind in NORMATIVE_KINDS:
                anchor = _shared_anchor(a, b)
                if anchor is not None:
                    found.append(
                        MemoryOverlap(
                            OverlapKind.SAME_CODE,
                            a.id,
                            b.id,
                            f"both give guidance on {anchor} ({a.kind.value}, {b.kind.value})",
                        )
                    )
                    continue
            wa, wb = words[a.id], words[b.id]
            if len(wa) >= 2 and len(wb) >= 2:
                similarity = len(wa & wb) / len(wa | wb)
                if similarity >= SIMILAR_TITLE:
                    found.append(
                        MemoryOverlap(
                            OverlapKind.SIMILAR_TITLE,
                            a.id,
                            b.id,
                            f"titles share {similarity:.0%} of their words",
                        )
                    )
    return found


# -- secrets ------------------------------------------------------------------------------
# Memories are exported, shared and shown to agents, so credentials must not enter them
# (ADR 0059). Only well-known token formats: a generic "looks random" check would
# reject hashes and ids that belong in engineering notes.

_SECRET_PATTERNS = (
    ("an AWS access key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("a private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    (
        "a GitHub token",
        re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,})"),
    ),
    ("a Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("an API key", re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{24,}")),
    ("a Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    (
        "a JSON web token",
        re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
    ),
)


def secret_in(text: str) -> str | None:
    """What kind of credential ``text`` appears to contain, or None."""
    for label, pattern in _SECRET_PATTERNS:
        if pattern.search(text):
            return label
    return None


def redact_secrets(text: str) -> str:
    """``text`` with every credential of a known format replaced by a marker."""
    for label, pattern in _SECRET_PATTERNS:
        text = pattern.sub(f"[redacted {label}]", text)
    return text


def refuse_secrets(*texts: str) -> None:
    """Raise if any text appears to contain a credential."""
    from bitroot.domain.errors import InvalidInputError

    found = secret_in("\n".join(texts))
    if found:
        raise InvalidInputError(
            f"This memory appears to contain {found}. Memories are shared and shown to "
            "agents: describe where the credential lives instead of including it."
        )
