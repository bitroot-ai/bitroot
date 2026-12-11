"""Cross-agent memory on the real-world repositories, driven without any model.

Each agent is represented by the two entry points it really uses:

* Claude Code: ``bitroot mcp -p ROOT`` (its per-folder MCP entry) with clientInfo
  ``claude-code``, and the prompt hook fed a Claude ``UserPromptSubmit`` event.
* Codex: ``bitroot mcp`` started in a folder inside the project (Codex's entry has no
  ``-p``) with clientInfo ``codex-mcp-client``, and the prompt hook fed a Codex
  ``UserPromptSubmit`` event (extra ``turn_id``/``model`` fields).

Every step is a new process and a new session id ("fresh session"). A person's
approval is the CLI (``bitroot memory approve``), as in the product. Findings are
facts read from each repository's source. Uses a copy of each repository's index
(``homes/<name>-xagent``) so the indexing measurements stay untouched.

    python scripts/realworld/cross_agent_memory.py → docs/benchmarks/realworld-cross-agent.json
"""

from __future__ import annotations

import asyncio
import json
import shutil
import sys
import uuid
from pathlib import Path
from typing import Any

from mcp import Client, StdioServerParameters
from mcp.types import Implementation

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BENCH, BITROOT, RW_ROOT, env_for, home, repo_path, run

CLAUDE, CODEX = "claude-code", "codex-mcp-client"

# name: (claude finding, codex finding, conflicting finding, relevant prompts, unrelated prompt)
FINDINGS: dict[str, dict[str, Any]] = {
    "polar": {
        "claude": (
            "Repositories subclass RepositoryBase",
            "Data access goes through repository classes that subclass RepositoryBase in "
            "kit/repository/base.py; services call repositories, not raw SQL.",
            "convention",
            ["server/polar/kit/repository/base.py::RepositoryBase"],
            "Add a repository method to fetch archived products",
        ),
        "codex": (
            "AuthSubjectMiddleware resolves the auth subject",
            "Requests are authenticated by AuthSubjectMiddleware, which turns the bearer token "
            "into an auth subject; endpoints then use Authenticator dependencies.",
            "note",
            ["server/polar/auth/middlewares.py::AuthSubjectMiddleware"],
            "Change how bearer tokens are authenticated in the auth middleware",
        ),
        "conflict": (
            "Services may write raw SQL instead of repositories",
            "For speed, services can issue raw SQL directly rather than going through "
            "RepositoryBase subclasses.",
            "convention",
            ["server/polar/kit/repository/base.py::RepositoryBase"],
        ),
        "unrelated": "Update the marketing copy on the pricing landing page",
    },
    "nest": {
        "claude": (
            "Injector resolves constructor params",
            "Provider constructor dependencies are resolved by Injector.resolveConstructorParams; "
            "change DI resolution there, not in the scanner.",
            "note",
            ["packages/core/injector/injector.ts::Injector.resolveConstructorParams"],
            "Fix how the injector resolves optional constructor dependencies",
        ),
        "codex": (
            "RoutesResolver registers controller routes",
            "Controller routes reach the HTTP adapter through RoutesResolver.resolve, which uses "
            "RouterExplorer to read path metadata.",
            "note",
            ["packages/core/router/routes-resolver.ts::RoutesResolver.resolve"],
            "Change how controller routes are registered with the router",
        ),
        "conflict": (
            "DI resolution lives in the scanner",
            "Constructor dependency resolution is done by the module scanner, not the injector.",
            "note",
            ["packages/core/injector/injector.ts::Injector.resolveConstructorParams"],
        ),
        "unrelated": "Update the Japanese readme translation",
    },
    "excalidraw": {
        "claude": (
            "Actions run through ActionManager.executeAction",
            "User actions are created with register() and executed by ActionManager.executeAction; "
            "new actions must be registered, not called directly.",
            "convention",
            ["packages/excalidraw/actions/manager.tsx::ActionManager.executeAction"],
            "Add a new action that executes when the user presses a shortcut",
        ),
        "codex": (
            "Room scenes persist through saveToFirebase",
            "Collaboration room scenes are saved with saveToFirebase and loaded with "
            "loadFromFirebase in excalidraw-app/data/firebase.ts.",
            "note",
            ["excalidraw-app/data/firebase.ts::saveToFirebase"],
            "Change how room scenes are saved to Firebase",
        ),
        "conflict": (
            "Actions may be invoked directly",
            "Calling an action's perform() directly is fine; registering is optional.",
            "convention",
            ["packages/excalidraw/actions/manager.tsx::ActionManager.executeAction"],
        ),
        "unrelated": "Fix a typo in the Docker compose file",
    },
    "halo": {
        "claude": (
            "Security filter chain is built in WebServerSecurityConfig",
            "The Spring Security web filter chain is assembled in WebServerSecurityConfig from "
            "SecurityConfigurer beans.",
            "note",
            ["application/src/main/java/run/halo/app/infra/config/WebServerSecurityConfig.java"],
            "Change the web security filter chain configuration",
        ),
        "codex": (
            "HaloPluginManager loads and starts plugins",
            "Plugins are loaded and started by HaloPluginManager (PF4J).",
            "note",
            ["application/src/main/java/run/halo/app/plugin/HaloPluginManager.java"],
            "Change how the plugin manager starts plugins",
        ),
        "conflict": (
            "Security filters are configured in the UI router",
            "Security is enforced only by the console UI route guards.",
            "note",
            ["application/src/main/java/run/halo/app/infra/config/WebServerSecurityConfig.java"],
        ),
        "unrelated": "Update the Chinese translation of the README",
    },
    "ripgrep": {
        "claude": (
            "main.rs picks single-threaded or parallel search",
            "crates/core/main.rs chooses search or search_parallel depending on the thread count.",
            "note",
            ["crates/core/main.rs"],
            "Change when ripgrep searches in parallel in main.rs",
        ),
        "codex": (
            "WalkParallel walks directories in parallel",
            "The parallel directory walk lives in WalkParallel in crates/ignore/src/walk.rs.",
            "note",
            ["crates/ignore/src/walk.rs"],
            "Change how the parallel directory walker visits entries",
        ),
        "conflict": (
            "ripgrep is single-threaded",
            "ripgrep never searches in parallel.",
            "note",
            ["crates/core/main.rs"],
        ),
        "unrelated": "Update the Homebrew formula",
    },
}


def text_of(result: Any) -> str:
    return "".join(getattr(c, "text", "") for c in result.content)


async def mcp_call(
    name: str, agent: str, tool: str, args: dict[str, Any], writes: bool = False
) -> tuple[bool, str]:
    root = repo_path(name)
    if agent == CLAUDE:
        params = StdioServerParameters(
            command=BITROOT[0],
            args=[*BITROOT[1:], "mcp", "-p", str(root), *(["--allow-writes"] if writes else [])],
            env=env_for(name, xhome(name)),
        )
    else:  # Codex starts the server in its working folder, no -p
        sub = next(
            (p for p in sorted(root.iterdir()) if p.is_dir() and not p.name.startswith(".")), root
        )
        params = StdioServerParameters(
            command=BITROOT[0],
            args=[*BITROOT[1:], "mcp", *(["--allow-writes"] if writes else [])],
            env=env_for(name, xhome(name)),
            cwd=sub,
        )
    async with Client(params, client_info=Implementation(name=agent, version="0")) as client:
        result = await client.call_tool(tool, args)
        return bool(result.is_error), text_of(result)


def call(
    name: str, agent: str, tool: str, args: dict[str, Any], writes: bool = False
) -> tuple[bool, str]:
    return asyncio.run(mcp_call(name, agent, tool, args, writes))


def hook(name: str, agent: str, prompt: str) -> str:
    event: dict[str, Any] = {
        "hook_event_name": "UserPromptSubmit",
        "session_id": f"{agent}-{uuid.uuid4().hex[:8]}",
        "cwd": str(repo_path(name)),
        "prompt": prompt,
    }
    if agent == CODEX:
        event.update({"turn_id": "t1", "model": "gpt-x", "transcript_path": None})
    else:
        event.update({"transcript_path": "/dev/null", "permission_mode": "default"})
    out = run(["hook", "run"], name, home_dir=xhome(name), stdin=json.dumps(event))
    if not out["stdout"].strip():
        return ""
    return str(json.loads(out["stdout"])["hookSpecificOutput"]["additionalContext"])


def xhome(name: str) -> Path:
    return RW_ROOT / "homes" / f"{name}-xagent"


def record(
    name: str, agent: str, finding: tuple[Any, ...], supersedes: str | None = None
) -> dict[str, Any]:
    title, body, kind, anchors = finding[:4]
    args = {
        "title": title,
        "body": body,
        "kind": kind,
        "anchors": anchors,
        "source_ref": f"realworld-validation {agent}",
    }
    if supersedes:
        args["supersedes"] = supersedes
    err, text = call(name, agent, "record_engineering_memory", args, writes=True)
    if err:
        return {"error": text}
    return json.loads(text)


def approve(name: str, suggestion_id: str) -> dict[str, Any]:
    out = run(
        [
            "memory",
            "approve",
            suggestion_id[:8],
            "-p",
            str(repo_path(name)),
            "--author",
            "reviewer",
        ],
        name,
        home_dir=xhome(name),
        check=False,
    )
    return {"code": out["code"], "stderr": out["stderr"][-300:]}


def retrieval(name: str, agent: str, title: str, prompt: str) -> dict[str, Any]:
    """Does AGENT see the memory titled TITLE in a fresh session, through each path?"""
    err, mem = call(name, agent, "retrieve_memory", {"query": prompt})
    err2, ctx = call(name, agent, "retrieve_context", {"task": prompt})
    brief = hook(name, agent, prompt)
    found = json.loads(mem) if not err else []
    rank = next((i for i, m in enumerate(found, 1) if m.get("title") == title), None)
    author = next(
        (m.get("provenance", {}).get("author") for m in found if m.get("title") == title), None
    )
    confidence = next((m.get("confidence") for m in found if m.get("title") == title), None)
    return {
        "retrieve_memory_rank": rank,
        "retrieve_memory_count": len(found),
        "author": author,
        "confidence": confidence,
        "in_retrieve_context": title in ctx,
        "in_hook_briefing": title in brief,
        "hook_briefing_chars": len(brief),
        "errors": [t for e, t in ((err, mem), (err2, ctx)) if e],
    }


def main() -> None:
    results: dict[str, Any] = {}
    names = sys.argv[1:] or list(FINDINGS)
    for name in names:
        f = FINDINGS[name]
        if xhome(name).exists():
            shutil.rmtree(xhome(name))
        shutil.copytree(home(name), xhome(name))
        r: dict[str, Any] = {}
        claude_title, codex_title = f["claude"][0], f["codex"][0]
        # 1. Claude records; Codex looks before and after a person approves.
        rec = record(name, CLAUDE, f["claude"])
        r["claude_record"] = {k: rec.get(k) for k in ("outcome", "error", "note")}
        r["codex_sees_claude_before_approval"] = retrieval(
            name, CODEX, claude_title, f["claude"][4]
        )
        r["approve_claude"] = (
            approve(name, rec["suggestion"]["id"]) if "suggestion" in rec else None
        )
        r["codex_sees_claude"] = retrieval(name, CODEX, claude_title, f["claude"][4])
        # 2. Codex records; Claude looks after approval.
        rec2 = record(name, CODEX, f["codex"])
        r["codex_record"] = {k: rec2.get(k) for k in ("outcome", "error", "note")}
        r["approve_codex"] = (
            approve(name, rec2["suggestion"]["id"]) if "suggestion" in rec2 else None
        )
        r["claude_sees_codex"] = retrieval(name, CLAUDE, codex_title, f["codex"][4])
        # 3. Relevance: an unrelated task should not bring either finding.
        brief = hook(name, CLAUDE, f["unrelated"])
        r["unrelated_prompt"] = {
            "claude_in_briefing": claude_title in brief,
            "codex_in_briefing": codex_title in brief,
            "briefing_chars": len(brief),
        }
        # 4. Conflict: Codex suggests the opposite of Claude's finding, on the same anchor.
        rec3 = record(name, CODEX, f["conflict"])
        r["conflict_record"] = {k: rec3.get(k) for k in ("outcome", "error")}
        r["approve_conflict"] = (
            approve(name, rec3["suggestion"]["id"]) if "suggestion" in rec3 else None
        )
        ov = run(
            ["memory", "overlaps", "-p", str(repo_path(name)), "--json"],
            name,
            home_dir=xhome(name),
            check=False,
        )
        lst = run(
            ["memory", "list", "-p", str(repo_path(name)), "--json"], name, home_dir=xhome(name)
        )
        by_id = {m["id"]: m["title"] for m in json.loads(lst["stdout"])["memories"]}
        overlaps = (
            json.loads(ov["stdout"]).get("overlaps", []) if ov["code"] == 0 else ov["stderr"][-300:]
        )
        pairs = (
            [
                (
                    {by_id.get(o.get("first")), by_id.get(o.get("second"))},
                    o.get("kind"),
                    o.get("reason"),
                )
                for o in overlaps
            ]
            if isinstance(overlaps, list)
            else []
        )
        flagged = any({f["claude"][0], f["conflict"][0]} == t for t, _, _ in pairs)
        brief = hook(name, CLAUDE, f["claude"][4])
        r["conflict"] = {
            "overlaps_flagged_pair": flagged,
            "memory_kinds": [f["claude"][2], f["conflict"][2]],
            "overlaps": [[sorted(t), k, why] for t, k, why in pairs],
            "briefing_shows_original": f["claude"][0] in brief,
            "briefing_shows_conflicting": f["conflict"][0] in brief,
        }
        # 5. Persistence: a full re-index and new processes keep everything.
        run(["index", str(repo_path(name)), "--full"], name, home_dir=xhome(name))
        lst = run(
            ["memory", "list", "-p", str(repo_path(name)), "--json"], name, home_dir=xhome(name)
        )
        listed = json.loads(lst["stdout"])["memories"]
        r["after_full_reindex"] = {
            "titles": sorted(m["title"] for m in listed),
            "codex_sees_claude": retrieval(name, CODEX, claude_title, f["claude"][4]),
        }
        results[name] = r
        print(
            name,
            json.dumps(
                {
                    k: v
                    for k, v in r.items()
                    if k
                    in ("codex_sees_claude", "claude_sees_codex", "unrelated_prompt", "conflict")
                },
                default=str,
            )[:900],
        )
    out = BENCH / "realworld-cross-agent.json"
    prev = json.loads(out.read_text()) if out.exists() else {}
    prev.update(results)
    out.write_text(json.dumps(prev, indent=2, default=str) + "\n")


if __name__ == "__main__":
    main()
