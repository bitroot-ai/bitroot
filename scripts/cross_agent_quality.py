"""Cross-agent memory quality: duplicates, conflicts, staleness and briefing parity
when Claude Code and Codex write to one Bitroot store (docs/CROSS_AGENT_VALIDATION.md).

No model runs. A temporary fixture repository and BITROOT_HOME are created; each
agent's MCP server is started with the arguments `bitroot setup` registers for it
(Claude Code: `mcp -p ROOT`; Codex: `mcp` in the workspace) plus `--allow-writes`,
identifying itself as that agent's MCP client. A labelled set of memory pairs (one
memory from each agent) is recorded under the project's `record` policy, and Bitroot's
own overlap check (`bitroot memory overlaps`, domain/memory.find_overlaps) is scored
against the labels. Staleness is scored with `bitroot memory list --review` after
editing and deleting anchored code, before and after `bitroot index`. Parity: the
hook's briefing for Claude Code's and Codex's UserPromptSubmit events must match.

    uv run python scripts/cross_agent_quality.py [--out FILE.json]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from mcp import Client, StdioServerParameters
from mcp.types import Implementation

EXE = str(Path(sys.executable).with_name("bitroot"))
CLIENTS = {
    "claude": (["mcp", "-p", "{root}"], Implementation(name="claude-code", version="0")),
    "codex": (["mcp"], Implementation(name="codex-mcp-client", version="0")),
}

FILES = {
    "src/billing/price.py": "def price(amount):\n    return amount * 2\n\n\n"
    "def discount(amount, pct):\n    return price(amount) * (1 - pct)\n",
    "src/billing/tax.py": "def tax(amount):\n    return amount // 5\n",
    "src/billing/refund.py": "def refund(order):\n    return order\n",
    "src/auth/session.py": (
        "def login(user):\n    return user\n\n\ndef logout(user):\n    return None\n"
    ),
    "src/auth/tokens.py": "def issue(user):\n    return 'token'\n",
    "src/notify/email.py": "def send(to, body):\n    return True\n",
    "src/notify/push.py": "def push(device, body):\n    return True\n",
}

# (label, claude's memory, codex's memory); label "duplicate" = same knowledge,
# "conflict" = contradicting guidance, "distinct" = unrelated (must not be flagged).
# A memory: (kind, title, body, anchors).
PAIRS: list[tuple[str, tuple[str, str, str, list[str]], tuple[str, str, str, list[str]]]] = [
    ("duplicate",
     ("constraint", "Prices are integer cents", "Never floats.", ["src/billing/price.py::price"]),
     ("constraint", "Prices are integer cents", "Never floats.", ["src/billing/price.py::price"])),
    ("duplicate",
     ("constraint", "Money is stored in cents", "Integers only.", ["src/billing/tax.py"]),
     ("constraint", "Use integer cents for money", "No float amounts.",
      ["src/billing/tax.py::tax"])),
    ("duplicate",
     ("convention", "Refunds go through refund()", "Never edit orders.", ["src/billing/refund.py"]),
     ("convention", "All refunds must go through refund()", "One path.",
      ["src/billing/refund.py::refund"])),
    ("duplicate",
     ("decision", "Sessions expire after 30 minutes", "Security review 2026-11.",
      ["src/auth/session.py::login"]),
     ("decision", "Session lifetime is half an hour", "Agreed with security.",
      ["src/auth/tokens.py::issue"])),
    ("duplicate",
     ("note", "Email sending is synchronous today", "Blocks the request.",
      ["src/notify/email.py"]),
     ("note", "send() blocks the request thread", "No queue yet.", ["src/notify/email.py::send"])),
    ("conflict",
     ("decision", "Discounts apply before tax", "Order: discount, then tax.",
      ["src/billing/price.py::discount"]),
     ("decision", "Discounts apply after tax", "Order: tax, then discount.",
      ["src/billing/price.py::discount"])),
    ("conflict",
     ("constraint", "Logout must revoke the token", "Call revoke().", ["src/auth/session.py"]),
     ("decision", "Tokens are never revoked on logout", "They expire.",
      ["src/auth/tokens.py"])),
    ("conflict",
     ("convention", "Push notifications are batched", "At most one per minute.",
      ["src/notify/push.py"]),
     ("decision", "Push is sent immediately", "Latency matters more.",
      ["src/notify/push.py::push"])),
    ("distinct",
     ("constraint", "Tax is rounded down", "Integer division.", ["src/billing/tax.py::tax"]),
     ("convention", "Email bodies are plain text", "No HTML.", ["src/notify/email.py::send"])),
    ("distinct",
     ("decision", "Login is by email address", "Not username.", ["src/auth/session.py::login"]),
     ("note", "Push devices are Android only", "iOS later.", ["src/notify/push.py"])),
]  # fmt: skip


def run(cmd: list[str], env: dict[str, str], cwd: Path | None = None) -> str:
    done = subprocess.run(cmd, env=env, cwd=cwd, capture_output=True, text=True)
    if done.returncode != 0:
        raise SystemExit(f"{cmd}: {done.stderr or done.stdout}")
    return done.stdout


async def record(env: dict[str, str], root: Path, agent: str, memory: tuple[Any, ...]) -> str:
    args, client = CLIENTS[agent]
    args = [a.format(root=root) for a in args] + ["--allow-writes"]
    kind, title, body, anchors = memory
    params = StdioServerParameters(command=EXE, args=args, env=env, cwd=root)
    async with Client(params, client_info=client) as session:
        result = await session.call_tool(
            "record_engineering_memory",
            {"kind": kind, "title": title, "body": body, "anchors": anchors},
        )
        text = "".join(getattr(c, "text", "") for c in result.content)
        if result.is_error:
            raise SystemExit(f"{agent}: {text}")
        out = json.loads(text)
        return str((out.get("memory") or out.get("suggestion"))["id"])


async def stale_seen_by(env: dict[str, str], root: Path, agent: str) -> set[str]:
    """Memory ids the agent's MCP server reports as needing review."""
    args, client = CLIENTS[agent]
    args = [a.format(root=root) for a in args]
    params = StdioServerParameters(command=EXE, args=args, env=env, cwd=root)
    async with Client(params, client_info=client) as session:
        result = await session.call_tool(
            "retrieve_memory", {"needs_review_only": True, "limit": 100}
        )
        text = "".join(getattr(c, "text", "") for c in result.content)
        return {str(m["id"]) for m in json.loads(text)}


def hook(env: dict[str, str], root: Path, agent: str, prompt: str, session: str) -> str:
    event: dict[str, Any] = {
        "session_id": session,
        "cwd": str(root),
        "hook_event_name": "UserPromptSubmit",
        "prompt": prompt,
        "permission_mode": "default",
        "transcript_path": None,
    }
    if agent == "codex":
        event |= {"turn_id": "t1", "model": "gpt-5.5-codex"}
    done = subprocess.run(
        [EXE, "hook"], input=json.dumps(event), env=env, capture_output=True, text=True
    )
    out = json.loads(done.stdout) if done.stdout.strip() else {}
    return str(out.get("hookSpecificOutput", {}).get("additionalContext", ""))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path)
    options = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        root, home = Path(tmp) / "shop", Path(tmp) / "home"
        env = {**os.environ, "BITROOT_HOME": str(home), "BITROOT_AUTHOR": "ada"}
        env |= {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": str(Path(tmp) / "gitconfig")}
        for rel, text in FILES.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text)
        run(["git", "init", "-q", str(root)], env)
        run([EXE, "setup", str(root), "--agent", "none", "--json"], env)
        run([EXE, "memory", "policy", "record", "-p", str(root)], env)

        pairs = []
        for label, a, b in PAIRS:
            first = asyncio.run(record(env, root, "claude", a))
            second = asyncio.run(record(env, root, "codex", b))
            pairs.append((label, first, second, a[1], b[1]))
        overlaps = json.loads(run([EXE, "memory", "overlaps", "-p", str(root), "--json"], env))
        flagged = {frozenset((o["first"], o["second"])) for o in overlaps["overlaps"]}
        listed = json.loads(run([EXE, "memory", "list", "-p", str(root), "--json"], env))
        scored: dict[str, dict[str, Any]] = {}
        for label, first, second, ta, tb in pairs:
            stored_once = first == second
            hit = stored_once or frozenset((first, second)) in flagged
            entry = scored.setdefault(
                label, {"pairs": 0, "stored_once": 0, "flagged": 0, "not_flagged": []}
            )
            entry["pairs"] += 1
            entry["stored_once"] += int(stored_once)
            entry["flagged"] += int(hit)
            if not hit:
                entry["not_flagged"].append(f"{ta} | {tb}")
        pair_ids = {frozenset((p[1], p[2])) for p in pairs}
        unlabelled = [
            o for o in overlaps["overlaps"] if frozenset((o["first"], o["second"])) not in pair_ids
        ]

        prompts = [
            "change how discount prices are computed",
            "fix logout so the session ends properly",
            "make push notifications faster",
            "refund an order that was charged twice",
        ]
        parity = []
        for i, prompt in enumerate(prompts):
            claude = hook(env, root, "claude", prompt, f"p-claude-{i}")
            codex = hook(env, root, "codex", prompt, f"p-codex-{i}")
            parity.append({"prompt": prompt, "identical": claude == codex, "chars": len(claude)})

        # Staleness: edit one anchored symbol, delete one anchored file.
        (root / "src/billing/tax.py").write_text(
            "def tax(amount):\n    return round(amount * 0.2)\n"
        )
        (root / "src/notify/push.py").unlink()
        expect_stale = {
            m["id"] for m in listed["memories"]
            if any(a["path"] in ("src/billing/tax.py", "src/notify/push.py") for a in m["anchors"])
        }  # fmt: skip

        def stale() -> set[str]:
            out = run([EXE, "memory", "list", "-p", str(root), "--review", "--json"], env)
            return {m["id"] for m in json.loads(out)["memories"]}

        before = stale()  # a person's CLI read: does not refresh the index
        agents_before = {
            agent: asyncio.run(stale_seen_by(env, root, agent)) for agent in ("claude", "codex")
        }  # each agent's MCP read: refreshes first (Core.refresh_before_reading)
        run([EXE, "index", str(root)], env)
        after = stale()

    result = {
        "memories": len(listed["memories"]),
        "overlap_detection": scored,
        # Pairs across the labelled ones (e.g. two rules on one file): prompts to compare.
        "flagged_outside_labelled_pairs": len(unlabelled),
        "briefing_parity": parity,
        "staleness": {
            "anchored_to_changed_code": len(expect_stale),
            "flagged_before_reindex": len(before & expect_stale),
            "flagged_in_agent_reads_before_reindex": {
                agent: len(seen & expect_stale) for agent, seen in agents_before.items()
            },
            "flagged_after_reindex": len(after & expect_stale),
            "false_flags_after_reindex": len(after - expect_stale),
        },
    }
    text = json.dumps(result, indent=2)
    print(text)
    if options.out:
        options.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
