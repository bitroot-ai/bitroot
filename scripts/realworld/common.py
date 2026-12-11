"""Shared helpers for the real-world validation scripts (Milestone 2).

Every repository gets its own BITROOT_HOME under ``$RW_ROOT/homes/<name>`` and is
cloned read-only into ``$RW_ROOT/repos/<name>`` at the commit pinned in repos.json.
Bitroot is run through its CLI as a subprocess, exactly as a user would run it.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
RW_ROOT = Path(os.environ.get("RW_ROOT", Path.home() / ".cache" / "bitroot-realworld"))
# BITROOT_BIN may be a command line ("python scripts/realworld/bitroot_more_words.py").
BITROOT = shlex.split(os.environ.get("BITROOT_BIN", str(REPO_ROOT / ".venv" / "bin" / "bitroot")))
HOME_TAG = os.environ.get("RW_HOME_TAG", "")  # separate homes for experiment variants
BENCH = REPO_ROOT / "docs" / "benchmarks"


def repos() -> list[dict[str, Any]]:
    return json.loads((HERE / "repos.json").read_text())


def repo_path(name: str) -> Path:
    return RW_ROOT / "repos" / name


def home(name: str) -> Path:
    return RW_ROOT / "homes" / (name + HOME_TAG)


def env_for(name: str, home_dir: Path | None = None) -> dict[str, str]:
    env = dict(os.environ)
    env["BITROOT_HOME"] = str(home_dir or home(name))
    return env


def run(
    args: list[str],
    name: str,
    *,
    timed: bool = False,
    home_dir: Path | None = None,
    stdin: str | None = None,
    check: bool = True,
) -> dict[str, Any]:
    """Run ``bitroot ARGS`` for repository NAME; returns stdout, wall time, peak RSS."""
    cmd = [*BITROOT, *args]
    if timed:
        cmd = ["/usr/bin/time", "-l", *cmd]
    t0 = time.perf_counter()
    proc = subprocess.run(
        cmd,
        env=env_for(name, home_dir),
        capture_output=True,
        text=True,
        input=stdin,
    )
    wall = time.perf_counter() - t0
    rss = None
    if timed:
        m = re.search(r"(\d+)\s+maximum resident set size", proc.stderr)
        rss = int(m.group(1)) if m else None
    if check and proc.returncode != 0:
        raise RuntimeError(f"{' '.join(args)} failed ({proc.returncode}): {proc.stderr[-2000:]}")
    return {
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "code": proc.returncode,
        "wall_s": round(wall, 3),
        "max_rss_mb": round(rss / 1e6, 1) if rss else None,
    }


def run_json(args: list[str], name: str, **kw: Any) -> Any:
    out = run([*args, "--json"], name, **kw)
    return json.loads(out["stdout"])


def du_kb(path: Path) -> int:
    out = subprocess.run(["du", "-sk", str(path)], capture_output=True, text=True).stdout
    return int(out.split()[0]) if out else 0


def git(name: str, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo_path(name)), *args],
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def append_jsonl(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as fh:
        fh.write(json.dumps(record, sort_keys=True) + "\n")


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
