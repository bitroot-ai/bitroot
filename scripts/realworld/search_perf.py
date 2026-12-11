"""Search accuracy and latency, incremental indexing, consistency and recovery.

    python scripts/realworld/search_perf.py search    → realworld-search.json
    python scripts/realworld/search_perf.py reliability → realworld-reliability.json

Search: exact-name lookups for symbols sampled from Bitroot's own index (does the
symbol come back?), for names sampled from the source by a regex (does a name the
parser may not store come back?), and latency through the CLI (one process per query,
as a script would) and through one MCP session (as an agent would).

Reliability runs on throwaway git worktrees of the clones, never on the clones:
edits, deletes and renames followed by an incremental index, checks that the index
matches the files, and an index killed part-way and then resumed.
"""

from __future__ import annotations

import asyncio
import json
import os
import random
import re
import shutil
import signal
import sqlite3
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from mcp import Client, StdioServerParameters
from mcp.types import Implementation

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BENCH, BITROOT, RW_ROOT, env_for, home, repo_path, repos, run

random.seed(20261205)
PARSED = ["polar", "excalidraw", "nest", "halo"]
CONST_RX = re.compile(
    r"^export const ([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?!\(|async|function|<)", re.M
)
JAVA_RX = re.compile(r"^public (?:final |abstract )*(?:class|interface|enum|record) (\w+)", re.M)
RUST_RX = re.compile(r"^pub (?:struct|enum|trait|fn) (\w+)", re.M)


def sample_symbols(name: str, n: int = 25) -> list[tuple[str, str, str]]:
    con = sqlite3.connect(home(name) / "bitroot.db")
    rows = con.execute(
        "SELECT name, qualified_name, path FROM symbols"
        " WHERE kind IN ('class','function','method','interface')"
        " AND length(name) >= 6 AND path NOT LIKE '%test%' AND path NOT LIKE '%spec%'"
    ).fetchall()
    counts: dict[str, int] = {}
    for r in rows:
        counts[r[0]] = counts.get(r[0], 0) + 1
    unique = [r for r in rows if counts[r[0]] == 1]  # one definition: a lookup has one right answer
    return random.sample(unique, min(n, len(unique)))


def sample_regex(
    name: str, rx: re.Pattern[str], exts: tuple[str, ...], n: int = 15
) -> list[tuple[str, str]]:
    root = repo_path(name)
    files = [
        p
        for p in subprocess.run(
            ["git", "-C", str(root), "ls-files"], capture_output=True, text=True
        ).stdout.split()
        if p.endswith(exts) and "test" not in p.lower()
    ]
    found = []
    for p in files:
        try:
            text = (root / p).read_text(errors="replace")
        except OSError:
            continue
        found += [(m.group(1), p) for m in rx.finditer(text) if len(m.group(1)) >= 6]
    return random.sample(found, min(n, len(found)))


def cli_search(
    name: str, query: str, kind: str | None = None
) -> tuple[list[dict[str, Any]], float]:
    args = ["search", query, "-p", str(repo_path(name)), "-n", "10", "--json"]
    if kind:
        args += ["-k", kind]
    out = run(args, name)
    data = json.loads(out["stdout"])
    return data.get("hits", data if isinstance(data, list) else []), out["wall_s"]


async def mcp_latencies(name: str, queries: list[str]) -> list[float]:
    params = StdioServerParameters(
        command=BITROOT[0],
        args=[*BITROOT[1:], "mcp", "-p", str(repo_path(name))],
        env=env_for(name),
    )
    times = []
    async with Client(
        params, client_info=Implementation(name="realworld-bench", version="0")
    ) as client:
        await client.call_tool("search_code", {"query": "warm up"})
        for q in queries:
            t0 = time.perf_counter()
            await client.call_tool("search_code", {"query": q})
            times.append(time.perf_counter() - t0)
        t0 = time.perf_counter()
        await client.call_tool("retrieve_context", {"task": queries[0]})
        times.append(-(time.perf_counter() - t0))  # negative marks the context call
    return times


def rank_of(hits: list[dict[str, Any]], name: str, path: str) -> int | None:
    for i, h in enumerate(hits, 1):
        if h.get("path") == path and (
            h.get("kind") == "file" or (h.get("title") or "").split(".")[-1] == name
        ):
            return i
    return None


def search() -> None:
    out: dict[str, Any] = {}
    for r in repos():
        name = r["name"]
        res: dict[str, Any] = {}
        lat: list[float] = []
        if name in PARSED:
            rows = []
            for sym, _qual, path in sample_symbols(name):
                hits, wall = cli_search(name, sym, "symbol")
                lat.append(wall)
                rows.append({"name": sym, "path": path, "rank": rank_of(hits, sym, path)})
            res["indexed_symbols"] = summarize(rows)
        if name in ("excalidraw", "polar", "nest", "halo"):
            rows = []
            for const, path in sample_regex(name, CONST_RX, (".ts", ".tsx")):
                hits, _ = cli_search(name, const)
                rows.append(
                    {
                        "name": const,
                        "path": path,
                        "rank": rank_of(hits, const, path),
                        "top": [h.get("title") for h in hits[:3]],
                    }
                )
            res["exported_constants"] = summarize(rows)
        if name == "halo":
            rows = []
            for cls, path in sample_regex(name, JAVA_RX, (".java",)):
                hits, _ = cli_search(name, cls)
                rows.append({"name": cls, "path": path, "rank": rank_of(hits, cls, path)})
            res["java_types"] = summarize(rows)
        if name == "ripgrep":
            rows = []
            for item, path in sample_regex(name, RUST_RX, (".rs",)):
                hits, _ = cli_search(name, item)
                rows.append(
                    {
                        "name": item,
                        "path": path,
                        "rank": rank_of(hits, item, path),
                        "top": [h.get("path") for h in hits[:3]],
                    }
                )
            res["rust_items"] = summarize(rows)
        queries = [x["name"] for v in res.values() for x in v["rows"]][:20] or ["search"]
        mcp = asyncio.run(mcp_latencies(name, queries))
        res["latency"] = {
            "cli_search_median_s": round(statistics.median(lat), 3) if lat else None,
            "mcp_search_median_ms": round(1000 * statistics.median([t for t in mcp if t > 0]), 1),
            "mcp_search_p90_ms": round(
                1000 * sorted(t for t in mcp if t > 0)[int(0.9 * len([t for t in mcp if t > 0]))], 1
            ),
            "mcp_retrieve_context_ms": round(-1000 * min(mcp), 1),
            "hook_briefing_s": hook_latency(name),
        }
        out[name] = res
        print(name, {k: {kk: vv for kk, vv in v.items() if kk != "rows"} for k, v in res.items()})
    (BENCH / "realworld-search.json").write_text(json.dumps(out, indent=2) + "\n")


def hook_latency(name: str) -> dict[str, float]:
    times = []
    for i in range(5):
        event = {
            "hook_event_name": "UserPromptSubmit",
            "session_id": f"lat-{i}-{time.time()}",
            "cwd": str(repo_path(name)),
            "prompt": "Fix the bug where the request handler fails on empty input",
        }
        times.append(run(["hook", "run"], name, stdin=json.dumps(event))["wall_s"])
    return {"median_s": round(statistics.median(times), 3), "max_s": round(max(times), 3)}


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    return {
        "n": n,
        "hit@1": sum(1 for r in rows if r["rank"] == 1),
        "hit@10": sum(1 for r in rows if r["rank"]),
        "misses": [r["name"] + " " + r["path"] for r in rows if not r["rank"]][:10],
        "rows": rows,
    }


# -- reliability --------------------------------------------------------------------------


def worktree(name: str, tag: str) -> Path:
    wt = RW_ROOT / "mutable" / f"{name}-{tag}"
    if wt.exists():
        subprocess.run(
            ["git", "-C", str(repo_path(name)), "worktree", "remove", "--force", str(wt)],
            check=False,
        )
        shutil.rmtree(wt, ignore_errors=True)
    subprocess.run(
        ["git", "-C", str(repo_path(name)), "worktree", "add", "-q", "--detach", str(wt), "HEAD"],
        check=True,
    )
    return wt


def fresh_home(tag: str) -> Path:
    h = RW_ROOT / "homes-mutable" / tag
    shutil.rmtree(h, ignore_errors=True)
    h.mkdir(parents=True)
    return h


def counts(h: Path) -> dict[str, int]:
    con = sqlite3.connect(h / "bitroot.db")
    q = lambda s: con.execute(s).fetchone()[0]  # noqa: E731
    return {
        "files": q("SELECT COUNT(*) FROM files"),
        "symbols": q("SELECT COUNT(*) FROM symbols"),
        "relationships": q("SELECT COUNT(*) FROM relationships"),
        "imports": q("SELECT COUNT(*) FROM imports"),
    }


EDITS = {
    "nest": (
        "packages/core/injector/injector.ts",
        "packages/common/index.ts",
        ".ts",
        "\nexport function realworldProbeFunction(): number {\n  return 42;\n}\n",
    ),
    "polar": (
        "server/polar/checkout/service.py",
        "server/polar/enums.py",
        ".py",
        "\n\ndef realworld_probe_function() -> int:\n    return 42\n",
    ),
}


def reliability() -> None:
    out: dict[str, Any] = {}
    for name, (edit_path, rename_path, ext, snippet) in EDITS.items():
        res: dict[str, Any] = {}
        wt = worktree(name, "edit")
        h = fresh_home(f"{name}-edit")
        run(["init", str(wt)], name, home_dir=h)
        first = run(["index", str(wt), "--json"], name, home_dir=h, timed=True)
        res["initial"] = {"wall_s": first["wall_s"], "max_rss_mb": first["max_rss_mb"], **counts(h)}
        probe = "realworldProbeFunction" if ext == ".ts" else "realworld_probe_function"
        # 1. one edited file
        with (wt / edit_path).open("a") as fh:
            fh.write(snippet)
        one = run(["index", str(wt), "--json"], name, home_dir=h, timed=True)
        hits = json.loads(
            run(["search", probe, "-p", str(wt), "-k", "symbol", "--json"], name, home_dir=h)[
                "stdout"
            ]
        )
        hits = hits.get("hits", hits)
        res["edit_one_file"] = {
            "wall_s": one["wall_s"],
            "changes": json.loads(one["stdout"])["changes"],
            "probe_found": any(x.get("path") == edit_path for x in hits),
        }
        # 2. twenty edited files
        files = [
            p
            for p in subprocess.run(
                ["git", "-C", str(wt), "ls-files", f"*{ext}"], capture_output=True, text=True
            ).stdout.split()
            if "test" not in p
        ][:20]
        for p in files:
            with (wt / p).open("a") as fh:
                fh.write("\n// realworld touch\n" if ext == ".ts" else "\n# realworld touch\n")
        many = run(["index", str(wt), "--json"], name, home_dir=h, timed=True)
        res["edit_20_files"] = {
            "wall_s": many["wall_s"],
            "changes": json.loads(many["stdout"])["changes"],
        }
        # 3. delete one file and rename another
        (wt / edit_path).unlink()
        new = rename_path.replace(ext, f"_renamed{ext}")
        (wt / rename_path).rename(wt / new)
        dr = run(["index", str(wt), "--json"], name, home_dir=h, timed=True)
        con = sqlite3.connect(h / "bitroot.db")
        stored = {p for (p,) in con.execute("SELECT path FROM files")}
        probe_left = con.execute(
            "SELECT COUNT(*) FROM symbols WHERE name = ?", (probe,)
        ).fetchone()[0]
        dangling = con.execute(
            "SELECT COUNT(*) FROM relationships"
            " WHERE target_path IS NOT NULL AND target_path NOT IN "
            "(SELECT path FROM files)"
        ).fetchone()[0]
        res["delete_and_rename"] = {
            "wall_s": dr["wall_s"],
            "changes": json.loads(dr["stdout"])["changes"],
            "deleted_gone": edit_path not in stored,
            "old_name_gone": rename_path not in stored,
            "new_name_stored": new in stored,
            "probe_symbol_left": probe_left,
            "relationships_to_missing_files": dangling,
        }
        doc = run(["doctor", str(wt), "--json"], name, home_dir=h, check=False)
        res["doctor_after_edits"] = {
            "exit": doc["code"],
            "health": json.loads(doc["stdout"]).get("health"),
        }
        # Index of the edited tree from scratch must match the incremental one.
        h2 = fresh_home(f"{name}-edit-clean")
        run(["init", str(wt)], name, home_dir=h2)
        run(["index", str(wt)], name, home_dir=h2)
        res["incremental_equals_clean"] = {"incremental": counts(h), "clean": counts(h2)}
        # 4. interrupted index: kill -9 part-way through a first index, then resume.
        h3 = fresh_home(f"{name}-kill")
        run(["init", str(wt)], name, home_dir=h3)
        env = env_for(name, h3)
        proc = subprocess.Popen(
            [*BITROOT, "index", str(wt)],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        delay = 1.5 if name == "nest" else 6.0
        time.sleep(delay)
        killed = proc.poll() is None
        if killed:
            os.kill(proc.pid, signal.SIGKILL)
        proc.wait()
        st = run(["status", str(wt), "--json"], name, home_dir=h3, check=False)
        dk = run(["doctor", str(wt), "--json"], name, home_dir=h3, check=False)
        again = run(["index", str(wt), "--json"], name, home_dir=h3, check=False)
        st2 = json.loads(run(["status", str(wt), "--json"], name, home_dir=h3)["stdout"])
        res["interrupted_index"] = {
            "killed_after_s": delay if killed else None,
            "killed": killed,
            "status_after_kill": json.loads(st["stdout"]).get("index_state")
            if st["code"] == 0
            else st["stderr"][-300:],
            "last_run_after_kill": (json.loads(st["stdout"]).get("last_run") or {}).get("status")
            if st["code"] == 0
            else None,
            "doctor_after_kill": json.loads(dk["stdout"]).get("health")
            if dk["code"] in (0, 1) and dk["stdout"]
            else dk["stderr"][-300:],
            "doctor_exit": dk["code"],
            "reindex_exit": again["code"],
            "reindex_stderr": again["stderr"][-300:],
            "state_after_reindex": st2.get("index_state"),
            "counts_after_reindex": counts(h3),
            "matches_clean": counts(h3) == counts(h2),
        }
        out[name] = res
        print(name, json.dumps(res, default=str)[:1500])
        subprocess.run(
            ["git", "-C", str(repo_path(name)), "worktree", "remove", "--force", str(wt)],
            check=False,
        )
    (BENCH / "realworld-reliability.json").write_text(json.dumps(out, indent=2) + "\n")


if __name__ == "__main__":
    {"search": search, "reliability": reliability}[sys.argv[1]]()
