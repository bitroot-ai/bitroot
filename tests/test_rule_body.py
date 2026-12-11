"""A rule's body as agents are given it: never cut mid-sentence (ADR 0051)."""

from __future__ import annotations

from datetime import UTC, datetime

from bitroot.domain.memory import (
    BODY_CHARS,
    BODY_SLACK,
    Confidence,
    Memory,
    MemoryKind,
    MemoryStatus,
    Provenance,
    SourceType,
    rule_body,
)

NOW = datetime(2026, 12, 8, tzinfo=UTC)


def rule(body: str, ref: str | None = "import:CLAUDE.md#workflow") -> Memory:
    return Memory(
        "abcd1234", "p", MemoryKind.INSTRUCTION, "Workflow", body, MemoryStatus.ACTIVE,
        Confidence.ASSERTED, Provenance(SourceType.SYSTEM, "bitroot", ref), NOW, NOW, None,
    )  # fmt: skip


def test_a_short_body_is_kept_whole_on_one_line() -> None:
    assert rule_body(rule("Use cents.\n\nNever floats.")) == "Use cents. Never floats."


def test_a_long_body_ends_on_the_last_whole_sentence_that_fits() -> None:
    first = "Prices are integers in cents, never floats, everywhere in the billing code. "
    body = first * 3 + "This last sentence would run past the limit and must not be cut."
    text = rule_body(rule(body))
    assert text == (first * 3).strip() + " (more in CLAUDE.md)"


def test_numbered_items_are_not_sentence_ends_and_a_cut_falls_before_an_item() -> None:
    body = (
        "1. **Package Development**: Work in `packages/*` for editor features "
        "2. **App Development**: Work in `excalidraw-app/` for app-specific features "
        "3. **Testing**: Always run `pnpm test:update` before committing "
        "4. **Type Safety**: Use `pnpm test:typecheck` to verify TypeScript "
        "5. **Formatting**: run pnpm fix."
    )
    text = rule_body(rule(body))
    assert text.endswith("before committing (more in CLAUDE.md)")
    assert "4." not in text


def test_abbreviations_do_not_end_a_sentence() -> None:
    body = "Prefer pure functions, e.g. in the parser. " + "x " * 150
    text = rule_body(rule(body))
    assert not text.startswith("Prefer pure functions, e.g. (")


def test_a_sentence_running_a_little_past_the_limit_is_kept_whole() -> None:
    long_first = "word " * (BODY_CHARS // 5 + 10) + "end."
    body = long_first + " Then another sentence follows here."
    text = rule_body(rule(body))
    assert text == long_first + " (more in CLAUDE.md)"
    assert len(long_first) <= BODY_CHARS + BODY_SLACK


def test_with_no_sentence_end_in_reach_it_cuts_at_a_word() -> None:
    text = rule_body(rule("word " * 200))
    assert text.endswith("word… (more in CLAUDE.md)")
    assert len(text) <= BODY_CHARS + len(" (more in CLAUDE.md)")


def test_a_rule_that_was_not_imported_marks_the_cut_without_a_file() -> None:
    body = "First sentence is long enough to count as most of the body here. " * 5
    text = rule_body(rule(body, ref=None))
    assert text.endswith("here. …")
    assert "more in" not in text


def test_an_adr_is_named_by_its_path() -> None:
    body = "We decided this for a reason that takes a while to explain properly. " * 5
    text = rule_body(rule(body, ref="import:docs/adr/0007-search.md#adr"))
    assert text.endswith("(more in docs/adr/0007-search.md)")
