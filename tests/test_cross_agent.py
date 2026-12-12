"""Cross-agent validation: Claude Code and Codex share one BitRoot core.

Results and how to reproduce them: docs/CROSS_AGENT_VALIDATION.md.

Every test drives the entry points the agents themselves use, as separate processes
against one BITROOT_HOME, with no model:

- the prompt hook, ``bitroot hook``, fed each agent's own ``UserPromptSubmit`` event
  (Claude Code's fields; Codex 0.174's ``user-prompt-submit.command.input`` schema)
  and checked against what that agent accepts back;
- the MCP server, started with the exact arguments ``bitroot setup`` registers for each
  agent (Claude Code: ``mcp -p ROOT``, per folder; Codex: ``mcp``, started in the
  workspace) and identifying itself as each agent's MCP client does;
- the CLI a person uses to approve, list and verify memories.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("mcp")

from mcp import Client, StdioServerParameters
from mcp.types import Implementation

from bitroot.config import HOME_ENV_VAR, Settings
from bitroot.core import Core
from bitroot.interfaces.cli.agents import ClaudeCode, CodexCli

EXE = str(Path(sys.executable).with_name("bitroot"))
CLAUDE_CLIENT = Implementation(name="claude-code", version="2.1.323")
CODEX_CLIENT = Implementation(name="codex-mcp-client", version="0.174.0")

# What Codex 0.174 accepts from a UserPromptSubmit hook (its embedded JSON schema
# ``user-prompt-submit.command.output``; both objects are additionalProperties: false).
CODEX_OUTPUT_KEYS = {
    "continue",
    "decision",
    "hookSpecificOutput",
    "reason",
    "stopReason",
    "suppressOutput",
    "systemMessage",
}
CODEX_SPECIFIC_KEYS = {"additionalContext", "hookEventName"}

FILES = {
    "src/billing/price.py": (
        "def price(amount):\n    return amount * 2\n\n\n"
        "def discount(amount, pct):\n    return price(amount) * (1 - pct)\n"
    ),
    "src/billing/checkout.py": (
        "from billing.price import discount\n\n\n"
        "def checkout(amount):\n    return discount(amount, 0.1)\n"
    ),
    "src/auth/session.py": (
        "def login(user, password):\n    return user\n\n\ndef logout(user):\n    return None\n"
    ),
    "tests/test_price.py": (
        "from billing.price import price\n\n\ndef test_price():\n    assert price(1) == 2\n"
    ),
}


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=True)


@pytest.fixture(autouse=True)
def isolated_git(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "Test")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "test@example.invalid")


@pytest.fixture
def env(bitroot_home: Path) -> dict[str, str]:
    return {**os.environ, HOME_ENV_VAR: str(bitroot_home), "BITROOT_AUTHOR": "ada"}


def cli(env: dict[str, str], *args: str, cwd: Path | None = None) -> str:
    done = subprocess.run([EXE, *args], env=env, cwd=cwd, capture_output=True, text=True)
    assert done.returncode == 0, (args, done.stdout, done.stderr)
    return done.stdout


@pytest.fixture
def shop(tmp_path: Path, env: dict[str, str]) -> Path:
    """A git repository set up the way a person does it: `bitroot setup --agent none`."""
    root = tmp_path / "shop"
    for rel, text in FILES.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
    git(root, "init", "-q")
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "init")
    report = json.loads(cli(env, "setup", str(root), "--agent", "none", "--json"))
    assert report["files"] == len(FILES)
    return root


# -- each agent's entry points, as the agent calls them ---------------------------------


def claude_event(prompt: str, cwd: Path, session: str) -> dict[str, Any]:
    return {
        "session_id": session,
        "transcript_path": f"/tmp/{session}.jsonl",
        "cwd": str(cwd),
        "permission_mode": "default",
        "hook_event_name": "UserPromptSubmit",
        "prompt": prompt,
    }


def codex_event(prompt: str, cwd: Path, session: str) -> dict[str, Any]:
    """Every field Codex 0.174 requires in ``user-prompt-submit.command.input``."""
    return {
        "session_id": session,
        "turn_id": "turn-1",
        "transcript_path": None,
        "cwd": str(cwd),
        "hook_event_name": "UserPromptSubmit",
        "model": "gpt-5.5-codex",
        "permission_mode": "default",
        "prompt": prompt,
    }


def run_hook(env: dict[str, str], event: dict[str, Any], cwd: Path) -> dict[str, Any] | None:
    """`bitroot hook` as the agent runs it: event on stdin, JSON (or nothing) on stdout."""
    done = subprocess.run(
        [EXE, "hook"], input=json.dumps(event), env=env, cwd=cwd, capture_output=True, text=True
    )
    assert done.returncode == 0, done.stderr
    assert done.stderr == "", done.stderr
    return json.loads(done.stdout) if done.stdout.strip() else None


def briefing(output: dict[str, Any] | None) -> str:
    assert output is not None, "the hook added nothing"
    specific = output["hookSpecificOutput"]
    assert specific["hookEventName"] == "UserPromptSubmit"
    return str(specific["additionalContext"])


def assert_codex_accepts(output: dict[str, Any]) -> None:
    assert set(output) <= CODEX_OUTPUT_KEYS, output
    assert set(output["hookSpecificOutput"]) <= CODEX_SPECIFIC_KEYS, output
    assert isinstance(output["hookSpecificOutput"]["additionalContext"], str)


def server_args(adapter: ClaudeCode | CodexCli, root: Path) -> list[str]:
    """The server arguments `bitroot setup` registers with the agent, with every tool
    offered (these tests drive tools outside the core set; ADR 0057)."""
    command = adapter.add_command(EXE, root)
    return [a for a in command[command.index("--") + 2 :] if a != "--core-tools"]


async def _call(
    env: dict[str, str],
    args: list[str],
    cwd: Path,
    client: Implementation,
    calls: list[tuple[str, dict[str, Any]]],
) -> list[tuple[bool, str]]:
    params = StdioServerParameters(command=EXE, args=args, env=env, cwd=cwd)
    out = []
    async with Client(params, client_info=client) as session:
        for name, arguments in calls:
            result = await session.call_tool(name, arguments)
            text = "".join(getattr(c, "text", "") for c in result.content)
            out.append((bool(result.is_error), text))
    return out


def claude_mcp(
    env: dict[str, str], root: Path, *calls: tuple[str, dict[str, Any]], writes: bool = False
) -> list[tuple[bool, str]]:
    """A fresh Claude Code MCP session (the server Claude Code starts, -p ROOT)."""
    args = server_args(ClaudeCode(), root) + (["--allow-writes"] if writes else [])
    return asyncio.run(_call(env, args, root, CLAUDE_CLIENT, list(calls)))


def codex_mcp(
    env: dict[str, str], cwd: Path, *calls: tuple[str, dict[str, Any]], writes: bool = False
) -> list[tuple[bool, str]]:
    """A fresh Codex MCP session (one user-level entry, started in the workspace)."""
    args = server_args(CodexCli(), cwd) + (["--allow-writes"] if writes else [])
    return asyncio.run(_call(env, args, cwd, CODEX_CLIENT, list(calls)))


def ok(results: list[tuple[bool, str]]) -> list[str]:
    for failed, text in results:
        assert not failed, text
    return [text for _, text in results]


def record_call(title: str, body: str, kind: str, anchors: list[str]) -> tuple[str, dict[str, Any]]:
    return (
        "record_engineering_memory",
        {"title": title, "body": body, "kind": kind, "anchors": anchors},
    )


# -- the integration surface -------------------------------------------------------------


def test_setup_gives_each_agent_the_server_shape_the_tests_drive(shop: Path) -> None:
    assert server_args(ClaudeCode(), shop) == ["mcp", "-p", str(shop)]
    assert server_args(CodexCli(), shop) == ["mcp"]


def test_both_agents_resolve_the_same_project(
    shop: Path, env: dict[str, str], tmp_path: Path
) -> None:
    """Claude Code names the root; Codex starts in whatever folder it was opened in,
    including a subfolder or a symlinked path. All land on one project."""
    link = tmp_path / "shop-link"
    link.symlink_to(shop)
    claude = json.loads(ok(claude_mcp(env, shop, ("get_project_structure", {})))[0])
    seen = {claude["status"]["project"]["id"]}
    for cwd in (shop, shop / "src" / "billing", link, link / "src"):
        codex = json.loads(ok(codex_mcp(env, cwd, ("get_project_structure", {})))[0])
        seen.add(codex["status"]["project"]["id"])
    assert len(seen) == 1, seen


# -- A: Claude Code records a decision, Codex retrieves it ------------------------------


def test_a_decision_recorded_by_claude_reaches_codex(shop: Path, env: dict[str, str]) -> None:
    (suggested,) = ok(
        claude_mcp(
            env,
            shop,
            record_call(
                "Prices are integer cents",
                "Decision: store and compute every price as integer cents; never floats.",
                "decision",
                ["src/billing/price.py::price"],
            ),
            writes=True,
        )
    )
    result = json.loads(suggested)
    assert result["outcome"] == "suggested"  # ADR 0034: a person approves agents' memories
    # Not a team memory yet: Codex does not see it through any path.
    prompt = "change how discount prices are computed in billing"
    before = run_hook(env, codex_event(prompt, shop, "codex-a0"), shop)
    assert before is None or "integer cents" not in briefing(before)
    cli(env, "memory", "approve", result["suggestion"]["id"][:8], "-p", str(shop))

    # Codex, through its hook (fresh process, its own event format)...
    output = run_hook(env, codex_event(prompt, shop / "src", "codex-a1"), shop / "src")
    assert output is not None
    assert_codex_accepts(output)
    text = briefing(output)
    assert "Prices are integer cents" in text and "decision" in text

    # ...and through its MCP server, with who recorded it and how far it is trusted.
    memories, context = ok(
        codex_mcp(
            env,
            shop,
            ("retrieve_memory", {"query": "integer cents prices"}),
            ("retrieve_context", {"task": prompt}),
        )
    )
    (memory,) = json.loads(memories)
    assert memory["title"] == "Prices are integer cents"
    assert memory["provenance"]["author"] == "claude-code"
    assert memory["provenance"]["source_type"] == "agent"
    assert memory["confidence"] == "asserted"
    assert "Prices are integer cents" in context


# -- B: Codex records a finding, Claude Code retrieves it -------------------------------


def test_b_finding_recorded_by_codex_reaches_claude(shop: Path, env: dict[str, str]) -> None:
    # This team lets agents record bugs at once (ADR 0034).
    cli(env, "memory", "policy", "record", "--kind", "bug", "-p", str(shop))
    (recorded,) = ok(
        codex_mcp(
            env,
            shop / "src" / "auth",
            record_call(
                "logout keeps the session alive",
                "Finding: logout() returns None without clearing the session token.",
                "bug",
                ["src/auth/session.py::logout"],
            ),
            writes=True,
        )
    )
    result = json.loads(recorded)
    assert result["outcome"] == "recorded", result
    assert result["memory"]["provenance"]["author"] == "codex-mcp-client"

    prompt = "fix the logout flow in the auth session code"
    text = briefing(run_hook(env, claude_event(prompt, shop, "claude-b1"), shop))
    assert "logout keeps the session alive" in text

    memories, outline = ok(
        claude_mcp(
            env,
            shop,
            ("retrieve_memory", {"path": "src/auth/session.py"}),
            ("get_file_outline", {"path": "src/auth/session.py"}),
        )
    )
    (memory,) = json.loads(memories)
    assert memory["provenance"]["author"] == "codex-mcp-client"
    assert memory["confidence"] == "asserted"
    # Results that name the file carry the rules anchored to it (ADR 0030).
    assert "logout keeps the session alive" in outline

    listed = cli(env, "memory", "list", "-p", str(shop), "--json")
    authors = [m["provenance"]["author"] for m in json.loads(listed)["memories"]]
    assert authors == ["codex-mcp-client"]


# -- C: memory persists across fresh sessions and processes -----------------------------


def test_c_memory_and_briefing_state_persist_across_processes(
    shop: Path, env: dict[str, str]
) -> None:
    cli(
        env,
        "memory",
        "add",
        "constraint",
        "Checkout never calls the payment API twice",
        "-b",
        "Idempotency key per order.",
        "-f",
        "src/billing/checkout.py",
        "-p",
        str(shop),
        cwd=shop,
    )
    prompt = "refactor the checkout discount code in billing"
    rule = "Checkout never calls the payment API twice"

    # A Claude Code session: first prompt briefed, the follow-up does not repeat the rule.
    assert rule in briefing(run_hook(env, claude_event(prompt, shop, "c-claude"), shop))
    assert run_hook(env, claude_event(prompt + " again", shop, "c-claude"), shop) is None
    # A Codex session at the same time is briefed on its own: sessions do not mix.
    codex_first = run_hook(env, codex_event(prompt, shop, "c-codex"), shop)
    assert codex_first is not None and rule in briefing(codex_first)
    # A new Claude Code session (a restart) is briefed again.
    assert rule in briefing(run_hook(env, claude_event(prompt, shop, "c-claude-2"), shop))

    # Fresh MCP processes for each agent, one after the other, see the same memory.
    for _ in range(2):
        (text,) = ok(claude_mcp(env, shop, ("retrieve_memory", {"query": "payment API"})))
        assert rule in text
        (text,) = ok(codex_mcp(env, shop, ("retrieve_memory", {"query": "payment API"})))
        assert rule in text


def test_c_memory_survives_a_killed_server(shop: Path, env: dict[str, str]) -> None:
    """An agent quitting abruptly (SIGKILL) loses nothing already recorded."""
    cli(env, "memory", "policy", "record", "--kind", "note", "-p", str(shop))
    proc = subprocess.Popen(
        [EXE, "mcp", "--allow-writes"],
        cwd=shop,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert proc.stdin is not None and proc.stdout is not None

    def send(message: dict[str, Any]) -> dict[str, Any] | None:
        assert proc.stdin is not None and proc.stdout is not None
        proc.stdin.write(json.dumps(message) + "\n")
        proc.stdin.flush()
        if "id" not in message:
            return None
        return dict(json.loads(proc.stdout.readline()))

    send(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "codex-mcp-client", "version": "0.174.0"},
            },
        }
    )
    send({"jsonrpc": "2.0", "method": "notifications/initialized"})
    reply = send(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "record_engineering_memory",
                "arguments": {
                    "title": "Checkout totals are rounded once",
                    "body": "Round at the end, not per line.",
                    "kind": "note",
                    "anchors": ["src/billing/checkout.py"],
                },
            },
        }
    )
    assert reply is not None and not reply["result"].get("isError"), reply
    proc.kill()
    proc.wait(timeout=10)

    (text,) = ok(claude_mcp(env, shop, ("retrieve_memory", {"query": "rounded once"})))
    assert "Checkout totals are rounded once" in text
    assert json.loads(cli(env, "doctor", str(shop), "--json"))["health"] == "ok"


# -- conflicting and duplicate memories from two agents ---------------------------------


def test_conflicting_decisions_from_two_agents_are_both_shown_and_flagged(
    shop: Path, env: dict[str, str]
) -> None:
    for kind in ("decision",):
        cli(env, "memory", "policy", "record", "--kind", kind, "-p", str(shop))
    (a,) = ok(
        claude_mcp(
            env,
            shop,
            record_call(
                "Discounts are applied before tax",
                "Decision: apply discount() before computing tax.",
                "decision",
                ["src/billing/price.py::discount"],
            ),
            writes=True,
        )
    )
    (b,) = ok(
        codex_mcp(
            env,
            shop,
            record_call(
                "Discounts are applied after tax",
                "Decision: apply discount() after computing tax.",
                "decision",
                ["src/billing/price.py::discount"],
            ),
            writes=True,
        )
    )
    first, second = json.loads(a)["memory"]["id"], json.loads(b)["memory"]["id"]
    overlaps = json.loads(cli(env, "memory", "overlaps", "-p", str(shop), "--json"))
    pairs = [{o["first"], o["second"]} for o in overlaps["overlaps"]]
    assert {first, second} in pairs, overlaps
    text = briefing(
        run_hook(env, claude_event("change discount and tax order", shop, "conf"), shop)
    )
    assert "before tax" in text and "after tax" in text
    assert "may contradict each other" in text  # ADR 0045: marked for the agent
    assert "! 'Discounts are applied before tax' / 'Discounts are applied after tax'" in text

    # Resolving it: a person records the outcome and supersedes the loser.
    cli(env, "memory", "retract", second[:8], "--reason", "conflicts with the team decision",
        "-p", str(shop))  # fmt: skip
    text = briefing(
        run_hook(env, claude_event("change discount and tax order", shop, "conf2"), shop)
    )
    assert "before tax" in text and "after tax" not in text
    assert "may contradict" not in text


def test_the_same_suggestion_from_both_agents_is_kept_once(shop: Path, env: dict[str, str]) -> None:
    call = record_call(
        "Never log card numbers",
        "Card numbers must not reach logs.",
        "constraint",
        ["src/billing/checkout.py"],
    )
    (a,) = ok(claude_mcp(env, shop, call, writes=True))
    (b,) = ok(codex_mcp(env, shop, call, writes=True))
    assert json.loads(a)["suggestion"]["id"] == json.loads(b)["suggestion"]["id"], (a, b)
    pending = json.loads(cli(env, "memory", "suggestions", "-p", str(shop), "--json"))
    assert len(pending) == 1


# -- concurrent writes from both agents -------------------------------------------------


def test_concurrent_writes_from_both_agents_all_land(shop: Path, env: dict[str, str]) -> None:
    cli(env, "memory", "policy", "record", "--kind", "note", "-p", str(shop))
    n = 6

    async def agent(make: Any, root: Path, client: Implementation, tag: str) -> None:
        args = [*make(root), "--allow-writes"]
        params = StdioServerParameters(command=EXE, args=args, env=env, cwd=root)
        async with Client(params, client_info=client) as session:
            for i in range(n):
                result = await session.call_tool(
                    "record_engineering_memory",
                    {
                        "title": f"{tag} note number {i}",
                        "body": f"Written by {tag} while the other agent writes.",
                        "kind": "note",
                        "anchors": ["src/billing/price.py"],
                    },
                )
                assert not result.is_error, result

    async def both() -> None:
        await asyncio.gather(
            agent(lambda r: server_args(ClaudeCode(), r), shop, CLAUDE_CLIENT, "claude"),
            agent(lambda r: server_args(CodexCli(), r), shop, CODEX_CLIENT, "codex"),
            asyncio.to_thread(cli, env, "index", str(shop)),  # a re-index in between
        )

    asyncio.run(both())
    with Core.open(Settings(home=Path(env[HOME_ENV_VAR]))) as core:
        listed = core.memory.list_memories(shop)
        authors = sorted(m.provenance.author for m in listed)
    assert authors == ["claude-code"] * n + ["codex-mcp-client"] * n
    assert json.loads(cli(env, "doctor", str(shop), "--json"))["health"] == "ok"


# -- provenance of agent sessions ---------------------------------------------------------


def test_sessions_are_labelled_with_the_agent_whatever_tool_comes_first(
    shop: Path, env: dict[str, str]
) -> None:
    """Regression: the session's client name was taken only in retrieve_context, so a
    session that began with any other tool was recorded with no agent at all."""
    ok(codex_mcp(env, shop, ("retrieve_memory", {"query": "prices"})))
    ok(claude_mcp(env, shop, ("search_code", {"query": "discount"})))
    with Core.open(Settings(home=Path(env[HOME_ENV_VAR]))) as core:
        names = sorted(str(s.client_name) for s in core.history.sessions())
    assert names == ["claude-code", "codex-mcp-client"]


# -- BitRoot busy or unavailable ----------------------------------------------------------


@pytest.mark.parametrize("make_event", [claude_event, codex_event])
def test_the_hook_briefs_in_time_while_another_process_writes(
    shop: Path, env: dict[str, str], make_event: Any
) -> None:
    """Regression: with another writer holding the lock (an index run, another agent's
    server), recording the briefing waited SQLite's 30 s busy timeout, longer than the
    30 s both agents give the hook, so the briefing was lost although reads were free."""
    import sqlite3
    import time

    cli(env, "memory", "add", "constraint", "Checkout never double charges", "-f",
        "src/billing/checkout.py", cwd=shop)  # fmt: skip
    db = sqlite3.connect(Path(env[HOME_ENV_VAR]) / "bitroot.db", isolation_level=None)
    db.execute("BEGIN IMMEDIATE")
    try:
        started = time.monotonic()
        output = run_hook(env, make_event("refactor the checkout code", shop, "busy"), shop)
        elapsed = time.monotonic() - started
    finally:
        db.execute("ROLLBACK")
        db.close()
    assert "Checkout never double charges" in briefing(output)
    assert elapsed < 10, elapsed
    log = (Path(env[HOME_ENV_VAR]) / "hook.log").read_text()
    assert "briefing not recorded in the history" in log


@pytest.mark.parametrize("make_event", [claude_event, codex_event])
def test_the_hook_stays_silent_when_bitroot_is_broken(
    shop: Path, env: dict[str, str], make_event: Any
) -> None:
    """A corrupt database: the agent's prompt goes through untouched, the error is logged."""
    db = Path(env[HOME_ENV_VAR]) / "bitroot.db"
    for extra in ("-wal", "-shm"):
        Path(str(db) + extra).unlink(missing_ok=True)
    db.write_bytes(b"not a database")
    assert run_hook(env, make_event("refactor the checkout code", shop, "broken"), shop) is None
    assert "file is not a database" in (db.parent / "hook.log").read_text()


@pytest.mark.parametrize("agent", ["claude", "codex"])
def test_mcp_reads_answer_while_another_process_writes(
    shop: Path, env: dict[str, str], agent: str
) -> None:
    """Regression: every tool call first wrote session bookkeeping, so with another
    writer holding the lock even read-only tools waited 30 s and then failed
    ("Error executing tool"). Reads now answer; the bookkeeping is skipped."""
    import sqlite3
    import time

    cli(env, "memory", "add", "constraint", "Checkout never double charges", "-f",
        "src/billing/checkout.py", cwd=shop)  # fmt: skip
    args = server_args(ClaudeCode() if agent == "claude" else CodexCli(), shop)
    client = CLAUDE_CLIENT if agent == "claude" else CODEX_CLIENT

    async def run() -> tuple[float, list[tuple[bool, str]]]:
        params = StdioServerParameters(command=EXE, args=args, env=env, cwd=shop)
        async with Client(params, client_info=client) as session:
            db = sqlite3.connect(Path(env[HOME_ENV_VAR]) / "bitroot.db", isolation_level=None)
            db.execute("BEGIN IMMEDIATE")
            try:
                started, out = time.monotonic(), []
                for name, arguments in (
                    ("retrieve_memory", {"query": "double charges"}),
                    ("retrieve_context", {"task": "refactor the checkout code"}),
                ):
                    result = await session.call_tool(name, arguments)
                    text = "".join(getattr(c, "text", "") for c in result.content)
                    out.append((bool(result.is_error), text))
                return time.monotonic() - started, out
            finally:
                db.execute("ROLLBACK")
                db.close()

    elapsed, results = asyncio.run(run())
    memories, context = ok(results)
    assert "Checkout never double charges" in memories
    assert "Checkout never double charges" in context
    # The bug waited 30 s for the lock and failed; shared CI runners take ~20 s here.
    assert elapsed < 28, elapsed


# -- the index follows the agents' edits (Core.refresh_before_reading) --------------------


@pytest.mark.parametrize("make_event", [claude_event, codex_event])
def test_briefings_follow_edited_and_deleted_code_without_reindexing(
    shop: Path, env: dict[str, str], make_event: Any
) -> None:
    """Regression for weakness W1: hook and MCP read the last index, so after an agent
    edited or deleted code later briefings showed its rules unflagged and pointed at
    deleted files until someone ran `bitroot index`."""
    cli(env, "memory", "add", "constraint", "Discount math stays in cents", "-s",
        "src/billing/price.py::discount", cwd=shop)  # fmt: skip
    cli(env, "memory", "add", "note", "Checkout is the only entry point", "-f",
        "src/billing/checkout.py", cwd=shop)  # fmt: skip
    prompt = "change the discount and checkout code in billing"
    before = briefing(run_hook(env, make_event(prompt, shop, "w1-before"), shop))
    assert "- constraint: Discount math stays in cents\n" in before + "\n"
    assert "- note: Checkout is the only entry point\n" in before + "\n"
    assert before.endswith("suggest it with record_engineering_memory, citing the evidence.")

    # The agent edits one anchored symbol and deletes the other anchored file.
    (shop / "src/billing/price.py").write_text(
        "def price(amount):\n    return amount * 2\n\n\n"
        "def discount(amount, pct):\n    return round(price(amount) * (1 - pct), 2)\n"
    )
    (shop / "src/billing/checkout.py").unlink()

    after = briefing(run_hook(env, make_event(prompt, shop, "w1-after"), shop))
    assert "Discount math stays in cents [needs review]" in after
    assert "Checkout is the only entry point [needs review]" in after
    assert "src/billing/checkout.py" not in after.split("Code to look at first")[-1]

    (stale,) = ok(codex_mcp(env, shop, ("retrieve_memory", {"needs_review_only": True})))
    assert {m["title"] for m in json.loads(stale)} == {
        "Discount math stays in cents",
        "Checkout is the only entry point",
    }


def test_a_large_change_is_left_to_the_indexer(
    shop: Path, env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """More changed files than REFRESH_MAX_CHANGED (a branch switch): the briefing reads
    the index as it is, quickly, rather than re-indexing inside the agent's deadline."""
    from bitroot import core as core_module

    monkeypatch.setattr(core_module, "REFRESH_MAX_CHANGED", 2)
    for i in range(3):
        (shop / f"src/new_{i}.py").write_text(f"def made_{i}():\n    return {i}\n")
    with Core.open(Settings(home=Path(env[HOME_ENV_VAR]))) as core:
        assert core.refresh_before_reading(shop) == "too_large"
        monkeypatch.setattr(core_module, "REFRESH_MAX_CHANGED", 200)
        assert core.refresh_before_reading(shop) == "refreshed"
        assert core.refresh_before_reading(shop) == "current"
        off = Core(Settings(home=core.settings.home, auto_refresh=False), core._conn)
        assert off.refresh_before_reading(shop) == "off"
        assert core.refresh_before_reading(shop.parent) == "unavailable"


def test_refresh_gives_way_to_another_writer(shop: Path, env: dict[str, str]) -> None:
    import sqlite3

    (shop / "src/new.py").write_text("def made():\n    return 1\n")
    db = sqlite3.connect(Path(env[HOME_ENV_VAR]) / "bitroot.db", isolation_level=None)
    db.execute("BEGIN IMMEDIATE")
    try:
        with Core.open(Settings(home=Path(env[HOME_ENV_VAR]))) as core:
            assert core.refresh_before_reading(shop) == "busy"
    finally:
        db.execute("ROLLBACK")
        db.close()
    with Core.open(Settings(home=Path(env[HOME_ENV_VAR]))) as core:
        assert core.refresh_before_reading(shop) == "refreshed"  # the next read catches up
        assert json.loads(cli(env, "doctor", str(shop), "--json"))["health"] == "ok"
