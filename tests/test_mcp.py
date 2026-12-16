"""The MCP server, exercised through a real MCP client (in-process and over stdio)."""

from __future__ import annotations

import asyncio
import dataclasses
import json
import os
import subprocess
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("mcp")

from mcp import Client, StdioServerParameters
from mcp.types import Implementation

from bitroot.config import HOME_ENV_VAR, Settings
from bitroot.core import Core
from bitroot.domain.memory import MemoryKind, RecordingMode
from bitroot.interfaces.mcp.server import build_server

READ_TOOLS = {
    "get_project_structure",
    "get_architecture",
    "get_file_outline",
    "search_code",
    "retrieve_context",
    "retrieve_memory",
    "get_relationships",
    "analyze_change_impact",
    "list_http_routes",
    "get_file_history",
}
WRITE_TOOLS = {"record_engineering_memory", "refresh_index"}
SUGGEST_TOOLS = {"record_engineering_memory"}  # offered by default (ADR 0059)
# Always offered: writes only to BitRoot's own context history, never project knowledge.
HISTORY_TOOLS = {"rate_context"}
# Offered only with all_projects=True (ADR 0026).
MULTI_PROJECT_TOOLS = {"list_projects"}

FILES = {
    "src/billing/price.py": (
        "def price(amount):\n    return amount * 2\n\n\n"
        "def discount(amount, pct):\n    return price(amount) * (1 - pct)\n"
    ),
    "src/billing/checkout.py": (
        "from billing.price import discount\n\n\n"
        "def checkout(amount):\n    return discount(amount, 0.1)\n"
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
def settings(bitroot_home: Path) -> Settings:
    return Settings(home=bitroot_home)


@pytest.fixture
def shop(settings: Settings, tmp_path: Path) -> Path:
    root = tmp_path / "shop"
    for rel, text in FILES.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "initial")
    with Core.open(settings) as core:
        core.projects.init_project(root)
        core.index.index_project(root)
    return root


Session = Callable[[str, dict[str, Any]], Awaitable[tuple[bool, str]]]


def with_client(
    root: Path,
    settings: Settings,
    body: Callable[[Client, Session], Awaitable[None]],
    allow_writes: bool = False,
    client_name: str | None = None,
    all_projects: bool = False,
) -> None:
    async def main() -> None:
        info = Implementation(name=client_name, version="0") if client_name is not None else None
        server = build_server(root, allow_writes, settings, all_projects=all_projects)
        async with Client(server, client_info=info) as client:

            async def call(name: str, args: dict[str, Any]) -> tuple[bool, str]:
                result = await client.call_tool(name, args)
                text = "".join(getattr(c, "text", "") for c in result.content)
                return bool(result.is_error), text

            await body(client, call)

    asyncio.run(main())


def test_tools_are_read_only_unless_writes_are_allowed(shop: Path, settings: Settings) -> None:
    seen: dict[bool, dict[str, Any]] = {}

    for writes in (False, True):

        async def body(client: Client, _: Session, writes: bool = writes) -> None:
            seen[writes] = {t.name: t for t in (await client.list_tools()).tools}

        with_client(shop, settings, body, allow_writes=writes)

    assert set(seen[False]) == READ_TOOLS | HISTORY_TOOLS | SUGGEST_TOOLS
    assert set(seen[True]) == READ_TOOLS | WRITE_TOOLS | HISTORY_TOOLS
    for name in READ_TOOLS:
        annotations = seen[True][name].annotations
        assert annotations is not None and annotations.read_only_hint is True
    for name in WRITE_TOOLS:
        annotations = seen[True][name].annotations
        assert annotations is not None and annotations.read_only_hint is False
        assert annotations.destructive_hint is False
    rate = seen[False]["rate_context"].annotations
    assert rate is not None and rate.destructive_hint is False and rate.idempotent_hint is True


def test_no_suggest_serves_read_tools_only(settings: Settings) -> None:
    """ADR 0059: `bitroot mcp --no-suggest` keeps the server strictly read-only."""
    import asyncio

    server = build_server(Path.cwd(), settings=settings, suggest=False)
    names = {t.name for t in asyncio.run(server.list_tools())}
    assert names == READ_TOOLS | HISTORY_TOOLS
    assert "record_engineering_memory" not in (server.instructions or "")


def test_instructions_ask_for_suggestions_when_the_tool_is_offered(settings: Settings) -> None:
    """ADR 0060: the capture prompt comes with the suggestion tool."""
    server = build_server(Path.cwd(), settings=settings)
    assert "record_engineering_memory" in (server.instructions or "")


def test_read_tools_answer_from_the_index(shop: Path, settings: Settings) -> None:
    async def body(_: Client, call: Session) -> None:
        error, text = await call("get_project_structure", {"depth": 1})
        data = json.loads(text)
        assert data["status"]["file_count"] == 3
        assert {d["path"]: d["files"] for d in data["directories"]} == {"src": 2, "tests": 1}

        error, text = await call("get_architecture", {})
        assert not error and isinstance(json.loads(text), dict)

        error, text = await call("get_file_outline", {"path": "src/billing/price.py"})
        names = [s["qualified_name"] for s in json.loads(text)["symbols"]]
        assert names == ["price", "discount"]
        assert "content_hash" not in text and "project_id" not in text and "null" not in text

        error, text = await call("search_code", {"query": "discount", "kinds": ["symbol"]})
        hits = json.loads(text)["hits"]
        assert hits and hits[0]["ref"].startswith("src/billing/price.py::discount")

        error, text = await call("retrieve_context", {"task": "change how discount works"})
        assert not error and text.startswith("#") and "discount" in text

        error, text = await call(
            "get_relationships", {"target": "src/billing/price.py::price", "depth": 2}
        )
        found = {(r["path"], r.get("symbol")) for r in json.loads(text)["results"]}
        assert ("src/billing/price.py", "discount") in found
        assert ("src/billing/checkout.py", "checkout") in found

        error, text = await call(
            "get_relationships",
            {"target": "src/billing/price.py::price", "direction": "tests"},
        )
        assert "tests/test_price.py" in {r["path"] for r in json.loads(text)["results"]}

    with_client(shop, settings, body)


def test_tool_definitions_stay_small(shop: Path, settings: Settings) -> None:
    """ADR 0026: definitions are resent to the model on every turn. No generated
    titles or null unions; ``project`` only with all_projects, yet still accepted."""
    seen: dict[bool, list[Any]] = {}
    for multi in (False, True):

        async def body(client: Client, call: Session, multi: bool = multi) -> None:
            seen[multi] = (await client.list_tools()).tools
            if not multi:  # hidden, but an agent that sends it is still served
                error, text = await call("get_project_structure", {"project": str(shop)})
                assert not error and json.loads(text)["status"]["file_count"] == 3

        with_client(shop, settings, body, all_projects=multi)

    def walk(value: Any) -> list[Any]:
        if isinstance(value, dict):
            return [value, *(x for v in value.values() for x in walk(v))]
        if isinstance(value, list):
            return [x for v in value for x in walk(v)]
        return []

    for tool in seen[False]:
        nodes = walk(tool.input_schema)
        assert not any("title" in n for n in nodes), tool.name
        assert not any({"type": "null"} in n.get("anyOf", []) for n in nodes), tool.name
        assert "project" not in tool.input_schema.get("properties", {}), tool.name
    assert {
        t.name for t in seen[True]
    } == READ_TOOLS | HISTORY_TOOLS | SUGGEST_TOOLS | MULTI_PROJECT_TOOLS
    assert all(
        "project" in t.input_schema.get("properties", {})
        for t in seen[True]
        if t.name != "list_projects"
    )
    size = sum(len(json.dumps([t.name, t.description, t.input_schema])) for t in seen[False])
    # was 10,164 characters before ADR 0026; record_engineering_memory adds ~1,000 (ADR 0059)
    assert size < 6500, size


def test_list_projects_with_all_projects(shop: Path, settings: Settings) -> None:
    async def body(_: Client, call: Session) -> None:
        error, text = await call("list_projects", {})
        assert not error and [p["name"] for p in json.loads(text)] == ["shop"]

    with_client(shop, settings, body, all_projects=True)


def test_change_impact_through_mcp(shop: Path, settings: Settings) -> None:
    price = shop / "src/billing/price.py"
    price.write_text(price.read_text().replace("def price(amount):", "def price(amount, tax):"))

    async def body(_: Client, call: Session) -> None:
        error, text = await call("analyze_change_impact", {})
        assert not error
        report = json.loads(text)
        changed = [s for f in report["files"] for s in f["symbols"]]
        assert [(s["qualified_name"], s["signature_changed"]) for s in changed] == [("price", True)]
        assert "src/billing/price.py::discount" in {
            f"{i['path']}::{i['symbol']}" for i in report["known"]
        }
        assert "tests/test_price.py" in {i["path"] for i in report["tests"]}

    with_client(shop, settings, body)


def test_errors_are_tool_errors_with_stable_codes(shop: Path, settings: Settings) -> None:
    async def body(_: Client, call: Session) -> None:
        error, text = await call("get_file_outline", {"path": "missing.py"})
        assert error and "file_not_indexed:" in text

        error, text = await call("get_relationships", {"target": "src/billing/price.py::"})
        assert error and "invalid_input:" in text

        error, text = await call("get_project_structure", {"project": str(shop.parent)})
        assert error and "project_not_found" in text

        error, text = await call("get_project_structure", {"depth": 9})
        assert error  # rejected by the schema before reaching the Core

    with_client(shop, settings, body)


def test_unknown_arguments_are_errors_naming_the_valid_ones(shop: Path, settings: Settings) -> None:
    """QA2-5: a misnamed argument used to be dropped, so `analyze_change_impact(symbol=…)`
    analysed the working tree and returned an empty impact with no warning."""

    async def body(_: Client, call: Session) -> None:
        error, text = await call("analyze_change_impact", {"symbol": "price"})
        assert error and "invalid_input:" in text and "does not take symbol" in text
        assert "spec" in text and "staged" in text

        error, text = await call("search_code", {"query": "price", "limt": 3})
        assert error and "limt" in text

        # the hidden project argument and correct calls still work
        error, _ = await call("get_project_structure", {"project": str(shop)})
        assert not error
        error, _ = await call("analyze_change_impact", {"staged": False})
        assert not error

    with_client(shop, settings, body)


def test_an_empty_change_impact_says_nothing_was_analysed(shop: Path, settings: Settings) -> None:
    async def body(_: Client, call: Session) -> None:
        error, text = await call("analyze_change_impact", {})
        assert not error
        assert "nothing was analysed" in json.loads(text)["note"]

    with_client(shop, settings, body)


def test_project_argument_and_absolute_paths(shop: Path, settings: Settings) -> None:
    async def body(_: Client, call: Session) -> None:
        absolute = str(shop / "src/billing/checkout.py")
        error, text = await call("get_file_outline", {"path": absolute})
        assert not error and json.loads(text)["path"] == "src/billing/checkout.py"

        error, text = await call(
            "get_file_outline", {"path": "src/billing/checkout.py", "project": str(shop / "src")}
        )
        assert not error and json.loads(text)["path"] == "src/billing/checkout.py"

    # the server's default project is somewhere else entirely
    with_client(shop.parent, settings, body)


def test_agent_memories_wait_for_a_person_then_carry_agent_provenance(
    shop: Path, settings: Settings
) -> None:
    async def body(_: Client, call: Session) -> None:
        error, text = await call(
            "record_engineering_memory",
            {
                "title": "Prices are doubled before discounts",
                "body": "Discount applies to the doubled price.",
                "kind": "decision",
                "anchors": ["src/billing/price.py::discount"],
                "source_ref": "session-42",
            },
        )
        assert not error, text
        result = json.loads(text)
        assert result["outcome"] == "suggested" and "a person reviews it" in result["note"]
        suggestion = result["suggestion"]
        assert suggestion["provenance"] == {
            "source_type": "agent",
            "author": "test-agent",
            "source_ref": "session-42",
        }
        assert suggestion["anchors"] == [{"path": "src/billing/price.py", "symbol": "discount"}]

        # A suggestion is not knowledge: retrieval does not see it.
        error, text = await call("retrieve_memory", {"query": "doubled discounts"})
        assert json.loads(text) == []
        error, text = await call(
            "record_engineering_memory",
            {
                "title": "Prices are doubled before discounts",
                "body": "Discount applies to the doubled price.",
                "kind": "decision",
            },
        )
        assert json.loads(text)["outcome"] == "already_suggested"

        with Core.open(settings) as core:
            approved = core.memory_review.approve(shop, suggestion["id"], "ada")
        assert approved.memory.confidence.value == "asserted"

        error, text = await call("retrieve_memory", {"path": "src/billing/price.py"})
        (memory,) = json.loads(text)
        assert memory["title"] == "Prices are doubled before discounts"
        assert memory["provenance"]["author"] == "test-agent"
        assert memory["confidence"] == "asserted"
        assert memory["anchors"][0]["symbol"] == "discount"

        error, text = await call(
            "record_engineering_memory",
            {"title": "Named explicitly", "body": "b", "kind": "note", "author": "reviewer-bot"},
        )
        assert json.loads(text)["suggestion"]["provenance"]["author"] == "reviewer-bot"

        error, text = await call(
            "record_engineering_memory",
            {"title": "Bad anchor", "body": "b", "kind": "note", "anchors": ["nope.py"]},
        )
        assert error and "not in the index" in text

    with_client(shop, settings, body, allow_writes=True, client_name="test-agent")


def test_a_project_can_let_agents_record_some_kinds_directly(
    shop: Path, settings: Settings
) -> None:
    with Core.open(settings) as core:
        core.memory_review.set_policy(shop, RecordingMode.RECORD, "ada", [MemoryKind.BUG])

    async def body(_: Client, call: Session) -> None:
        _, text = await call(
            "record_engineering_memory",
            {"title": "Discount rounds down", "body": "Off by a cent.", "kind": "bug"},
        )
        result = json.loads(text)
        assert result["outcome"] == "recorded"
        assert result["memory"]["confidence"] == "asserted"
        _error, text = await call(
            "record_engineering_memory",
            {"title": "Always round half up", "body": "Finance rule.", "kind": "constraint"},
        )
        assert json.loads(text)["outcome"] == "suggested"
        _, text = await call("retrieve_memory", {})
        assert [m["title"] for m in json.loads(text)] == ["Discount rounds down"]

    with_client(shop, settings, body, allow_writes=True, client_name="test-agent")


def test_memory_without_an_author_is_refused(shop: Path, settings: Settings) -> None:
    async def body(_: Client, call: Session) -> None:
        error, text = await call(
            "record_engineering_memory",
            {"title": "Anonymous", "body": "b", "kind": "note", "author": "  "},
        )
        assert error and "no author" in text
        error, text = await call("retrieve_memory", {})
        assert json.loads(text) == []

    # a client that sends only a blank name has not identified itself
    with_client(shop, settings, body, allow_writes=True, client_name=" ")


def test_refresh_index_picks_up_new_code(shop: Path, settings: Settings) -> None:
    (shop / "src/billing/refund.py").write_text("def refund(amount):\n    return -amount\n")

    async def body(_: Client, call: Session) -> None:
        error, text = await call("get_file_outline", {"path": "src/billing/refund.py"})
        assert error
        error, text = await call("refresh_index", {})
        assert not error and json.loads(text)["changes"]["added"] == 1
        error, text = await call("get_file_outline", {"path": "src/billing/refund.py"})
        assert not error and "refund" in text

    manual = dataclasses.replace(settings, auto_refresh=False)  # BITROOT_AUTO_REFRESH=off
    with_client(shop, manual, body, allow_writes=True)


def test_tools_see_code_changed_since_the_last_index(shop: Path, settings: Settings) -> None:
    """Tool calls bring the index up to date first (Core.refresh_before_reading)."""
    (shop / "src/billing/refund.py").write_text("def refund(amount):\n    return -amount\n")

    async def body(_: Client, call: Session) -> None:
        error, text = await call("get_file_outline", {"path": "src/billing/refund.py"})
        assert not error and "refund" in text, text

    with_client(shop, settings, body)


def test_stdio_server_speaks_only_protocol_on_stdout(shop: Path, bitroot_home: Path) -> None:
    async def main() -> list[str]:
        params = StdioServerParameters(
            command=str(Path(sys.executable).with_name("bitroot")),
            args=["mcp", "-p", str(shop)],
            env={**os.environ, HOME_ENV_VAR: str(bitroot_home)},
        )
        async with Client(params) as client:
            tools = [t.name for t in (await client.list_tools()).tools]
            result = await client.call_tool("get_file_outline", {"path": "missing.py"})
            assert result.is_error  # logged by the server; must not corrupt stdout
            result = await client.call_tool("get_file_outline", {"path": "src/billing/price.py"})
            assert not result.is_error
            return tools

    assert set(asyncio.run(main())) == READ_TOOLS | HISTORY_TOOLS | SUGGEST_TOOLS


def test_a_memory_one_agent_records_reaches_another_over_stdio(
    shop: Path, bitroot_home: Path, tmp_path: Path
) -> None:
    """Claude Code's configuration (`mcp -p`) and Codex's (`mcp`, started in the
    project) share one memory store. What one agent suggests reaches the other only
    after a person approves it, and then with who recorded it and how far it is
    trusted (CODEX_INTEGRATION_PLAN, ADR 0033, ADR 0034)."""
    exe = str(Path(sys.executable).with_name("bitroot"))
    env = {**os.environ, HOME_ENV_VAR: str(bitroot_home)}

    async def record() -> str:
        params = StdioServerParameters(
            command=exe, args=["mcp", "-p", str(shop), "--allow-writes"], env=env
        )
        info = Implementation(name="claude-code", version="0")
        async with Client(params, client_info=info) as client:
            result = await client.call_tool(
                "record_engineering_memory",
                {
                    "title": "Prices are integer cents",
                    "body": "Never use floats for money in billing.",
                    "kind": "constraint",
                    "anchors": ["src/billing/price.py::price"],
                },
            )
            assert not result.is_error, result
            text = "".join(getattr(c, "text", "") for c in result.content)
            suggested = json.loads(text)
            assert suggested["outcome"] == "suggested"
            return str(suggested["suggestion"]["id"])

    async def recall(cwd: Path) -> tuple[bool, str]:
        params = StdioServerParameters(command=exe, args=["mcp"], env=env, cwd=cwd)
        info = Implementation(name="codex", version="0")
        async with Client(params, client_info=info) as client:
            tools = {t.name for t in (await client.list_tools()).tools}
            assert "record_engineering_memory" in tools  # suggestions on by default (ADR 0059)
            assert "refresh_index" not in tools  # index writes stay opt-in
            result = await client.call_tool("retrieve_memory", {"query": "money in billing"})
            text = "".join(getattr(c, "text", "") for c in result.content)
            return bool(result.is_error), text

    suggestion = asyncio.run(record())
    failed, text = asyncio.run(recall(shop / "src" / "billing"))
    assert not failed and json.loads(text) == [], text  # not approved yet

    approve = subprocess.run(
        [exe, "memory", "approve", suggestion[:8], "-p", str(shop), "--author", "ada"],
        env=env,
        capture_output=True,
        text=True,
    )
    assert approve.returncode == 0, approve.stderr
    failed, text = asyncio.run(recall(shop / "src" / "billing"))
    assert not failed, text
    assert "Prices are integer cents" in text
    assert "claude-code" in text and "asserted" in text

    outside = tmp_path / "elsewhere"
    outside.mkdir()
    failed, text = asyncio.run(recall(outside))
    assert failed and "project_not_found" in text and "bitroot init" in text, text


def test_briefings_can_be_rated_and_sessions_are_recorded(shop: Path, settings: Settings) -> None:
    import re

    async def body(_: Client, call: Session) -> None:
        error, text = await call("retrieve_context", {"task": "change how prices are computed"})
        assert not error
        match = re.search(r"Context id `([0-9a-f]+)`", text)
        assert match, text
        error, rated = await call(
            "rate_context", {"context_id": match.group(1), "rating": "partly", "note": "no tax"}
        )
        assert not error, rated
        assert json.loads(rated)["rated_by"] == "test-agent"
        error, text = await call("rate_context", {"context_id": "zzzz", "rating": "useful"})
        assert error and "query_not_found" in text

    with_client(shop, settings, body, client_name="test-agent")

    with Core.open(settings) as core:
        [session] = core.history.sessions()
        assert session.client_name == "test-agent"
        assert session.tool_calls == 3
        assert session.ended_at is not None
        [query] = core.history.queries(shop)
        assert query.session_id == session.id
        assert query.rating is not None and query.rating.value == "partly"
        assert query.rated_by == "test-agent"


def _add_rule(settings: Settings, shop: Path, title: str, body: str, path: str) -> None:
    from bitroot.domain.memory import MemoryKind, Provenance, SourceType
    from bitroot.services.memory import AnchorSpec, NewMemory

    with Core.open(settings) as core:
        core.memory.add(
            shop,
            NewMemory(
                kind=MemoryKind.CONSTRAINT,
                title=title,
                body=body,
                provenance=Provenance(SourceType.HUMAN, "team"),
                anchors=[AnchorSpec(shop / path)],
            ),
        )


def test_results_naming_a_file_carry_its_rules_once(shop: Path, settings: Settings) -> None:
    """ADR 0030: a rule anchored to a file reaches the agent with any tool that names
    that file, not only retrieve_context, and is not repeated in the same session."""
    _add_rule(
        settings, shop, "Prices are integer cents", "Never use float.", "src/billing/price.py"
    )

    async def body(_: Client, call: Session) -> None:
        error, text = await call("get_file_outline", {"path": "src/billing/price.py"})
        assert not error
        data, _, note = text.partition("\n\nTeam rules for these files (BitRoot memory):\n")
        assert json.loads(data)["path"] == "src/billing/price.py"
        assert "- constraint: Prices are integer cents — Never use float." in note

        error, text = await call("search_code", {"query": "discount price"})
        assert not error and "Team rules" not in text  # already given once
        json.loads(text)  # and the result is plain JSON again

        error, text = await call("get_file_outline", {"path": "src/billing/checkout.py"})
        assert not error and "Team rules" not in text  # nothing anchored there

    with_client(shop, settings, body)


def test_rules_in_a_briefing_are_not_repeated(shop: Path, settings: Settings) -> None:
    _add_rule(
        settings, shop, "Prices are integer cents", "Never use float.", "src/billing/price.py"
    )

    async def body(_: Client, call: Session) -> None:
        error, text = await call("retrieve_context", {"task": "change how prices are computed"})
        assert not error and "Prices are integer cents" in text
        error, text = await call("get_file_outline", {"path": "src/billing/price.py"})
        assert not error and "Team rules" not in text

    with_client(shop, settings, body)


def test_core_tools_offer_the_small_set_for_briefed_agents(settings: Settings) -> None:
    """ADR 0057: agents briefed by the hook get fewer tool definitions on every turn;
    opt-in write tools are unaffected."""
    import asyncio

    from bitroot.interfaces.mcp.server import CORE_TOOLS

    def names(**kwargs: Any) -> set[str]:
        server = build_server(Path.cwd(), settings=settings, **kwargs)
        return {t.name for t in asyncio.run(server.list_tools())}

    full = names(all_projects=True)
    core = names(all_projects=True, core_tools=True)
    assert names(core_tools=True) == (CORE_TOOLS | SUGGEST_TOOLS) - {"list_projects"}
    assert core == CORE_TOOLS | SUGGEST_TOOLS and core < full
    writes = names(allow_writes=True, core_tools=True) - names(core_tools=True)
    assert writes == {"refresh_index"}
