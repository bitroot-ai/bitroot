"""Context latency for each agent's path on a real repository (docs/CROSS_AGENT_VALIDATION.md).

No model runs. Measures, against an already indexed project in $BITROOT_HOME:
- `bitroot hook` end to end (process start included) for Claude Code's and Codex's
  UserPromptSubmit events;
- each agent's MCP server (Claude Code: `mcp -p ROOT`; Codex: `mcp` in the workspace):
  start-up to the tool list, then `retrieve_context` per call;
- `IndexService.refresh` with nothing changed (the cost of refreshing before a briefing).

    BITROOT_HOME=/tmp/x/home uv run bitroot setup /tmp/x/plane --agent none
    BITROOT_HOME=/tmp/x/home uv run python scripts/cross_agent_latency.py /tmp/x/plane
"""

from __future__ import annotations

import asyncio
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from mcp import Client, StdioServerParameters
from mcp.types import Implementation

from bitroot.config import Settings
from bitroot.core import Core

EXE = str(Path(sys.executable).with_name("bitroot"))
PROMPTS = [
    "add rate limiting to the issue comments api",
    "fix the workspace invitation email flow",
    "change how project members are listed",
    "add a filter for archived cycles",
    "speed up the issue search endpoint",
]


def stats(samples: list[float]) -> dict[str, int]:
    xs = sorted(samples)
    return {
        "n": len(xs),
        "median_ms": round(statistics.median(xs)),
        "p90_ms": round(xs[int(0.9 * (len(xs) - 1))]),
        "max_ms": round(xs[-1]),
    }


def hook_ms(root: Path, agent: str, i: int) -> float:
    event: dict[str, Any] = {
        "session_id": f"latency-{agent}-{i}-{time.time()}",
        "cwd": str(root),
        "hook_event_name": "UserPromptSubmit",
        "prompt": PROMPTS[i % len(PROMPTS)],
        "permission_mode": "default",
        "transcript_path": None,
    }
    if agent == "codex":
        event |= {"turn_id": "t1", "model": "gpt-5.5-codex"}
    started = time.perf_counter()
    done = subprocess.run([EXE, "hook"], input=json.dumps(event), capture_output=True, text=True)
    elapsed = (time.perf_counter() - started) * 1000
    if done.returncode != 0 or not done.stdout.strip():
        raise SystemExit(f"hook gave no briefing: {done.stderr}")
    return elapsed


async def mcp(root: Path, args: list[str], name: str) -> tuple[float, list[float]]:
    params = StdioServerParameters(command=EXE, args=args, env=dict(os.environ), cwd=root)
    started = time.perf_counter()
    async with Client(params, client_info=Implementation(name=name, version="0")) as session:
        await session.list_tools()
        startup = (time.perf_counter() - started) * 1000
        calls = []
        for prompt in PROMPTS * 2:
            t = time.perf_counter()
            result = await session.call_tool("retrieve_context", {"task": prompt})
            calls.append((time.perf_counter() - t) * 1000)
            if result.is_error:
                raise SystemExit(str(result.content))
    return startup, calls


def main() -> None:
    root = Path(sys.argv[1]).resolve()
    result: dict[str, Any] = {}
    for agent in ("claude", "codex"):
        hook_ms(root, agent, 0)  # warm the file cache
        result[f"hook_{agent}"] = stats([hook_ms(root, agent, i) for i in range(10)])
    for args, name in ((["mcp", "-p", str(root)], "claude-code"), (["mcp"], "codex-mcp-client")):
        startup, calls = asyncio.run(mcp(root, args, name))
        result[f"mcp_{name}_startup_ms"] = round(startup)
        result[f"mcp_{name}_retrieve_context"] = stats(calls)
    with Core.open(Settings.from_env()) as core:
        samples = []
        for _ in range(5):
            t = time.perf_counter()
            core.index.refresh(root)
            samples.append((time.perf_counter() - t) * 1000)
        result["index_refresh_nothing_changed"] = stats(samples)
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
