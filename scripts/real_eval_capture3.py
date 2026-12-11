"""Third capture evaluation (CAPTURE3_PLAN.md, ADR 0079): lessons learned by failing.

Reuses real_eval_capture.py with three changes, which apply to every session here:
agents get the shell tool (Bash, allowed without asking), T1 sessions also get the
PostToolUse hook, and the pairs are pairs_capture3.json. `--pilot` runs each pair's
T1 prompt cold (no BitRoot), to see whether agents fail at the command at all.

Scoring is from the session log, not the diff: `first_command` finds the first shell
command matching the pair's `command` pattern and whether it failed.

    uv run python scripts/real_eval_capture3.py run --work DIR --out FILE --wheel W --sha S \\
        --version V [--pilot | --control] [--capture listen]
    uv run python scripts/real_eval_capture3.py score FILE   # adds first-command fields
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "real_eval"))
import real_eval as pilot
import real_eval_capture as cap
import real_eval_memory as mem

pilot.SOURCES["portside"] = (Path.home() / "Projects" / "portside", "8b1564d")
pilot.CLAUDE_TOOLS = "Read,Edit,Write,Glob,Grep,Bash"
_real_run = pilot._run


def _run(cmd: list[str], tree: Path, log: Path, env: dict[str, str]) -> int:
    """The frozen command, with Bash allowed without a prompt."""
    return _real_run([*cmd, "--allowedTools", "Bash"], tree, log, env)


pilot._run = _run
_real_clone = pilot.clone


def _clone(repo: str, tree: Path) -> None:
    """The frozen clone, plus the source checkout's installed dependencies (a link to
    node_modules), so a session starts like a developer's own checkout, not a fresh one
    (CAPTURE4, after CAPTURE3 found "install first" dominated by fresh clones)."""
    _real_clone(repo, tree)
    modules = pilot.SOURCES[repo][0] / "node_modules"
    if modules.is_dir() and not (tree / "node_modules").exists():
        (tree / "node_modules").symlink_to(modules)


pilot.clone = _clone
_real_dumps = cap.imp.json.dumps


def first_command(log: Path, pattern: str, right: str) -> dict[str, Any]:
    """The first shell command (first line) matching ``pattern``; whether it was the
    right form already (it, or an earlier command, matches ``right``); and how many
    matching commands ran before the first right one. Exit codes are not used: agents
    pipe output through ``tail``, which hides them."""
    rx, ok = re.compile(pattern), re.compile(right)
    seen_right = False
    out: dict[str, Any] = {"first_cmd": None, "right_first": None, "tries": 0}
    for line in log.read_text(errors="replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        content = (event.get("message") or {}).get("content")
        if not isinstance(content, list) or event.get("type") != "assistant":
            continue
        for block in content:
            if not (isinstance(block, dict) and block.get("type") == "tool_use"):
                continue
            if block.get("name") != "Bash":
                continue
            cmd = str((block.get("input") or {}).get("command", "")).split("\n")[0]
            seen_right = seen_right or bool(ok.search(cmd))
            if not rx.search(cmd) or out["right_first"] is True:
                continue
            out["tries"] += 1
            if out["first_cmd"] is None:
                out["first_cmd"], out["right_first"] = cmd, seen_right
            if seen_right:
                out["right_first"] = out["right_first"] or False
                return out
    return out


def _with_post_tool_hook(obj: Any, *args: Any, **kwargs: Any) -> str:
    if isinstance(obj, dict) and "hooks" in obj and "Stop" in obj["hooks"]:
        hook = obj["hooks"]["UserPromptSubmit"][0]["hooks"]
        obj = {
            **obj,
            "hooks": {
                **obj["hooks"],
                "PostToolUse": [{"matcher": "Bash|Edit|Write|MultiEdit", "hooks": hook}],
            },
        }
    return _real_dumps(obj, *args, **kwargs)


def score(file: Path) -> None:
    name = "pairs_capture3.json" if "capture3" in str(file) else "pairs_capture4.json"
    pairs = {p["id"]: p for p in json.loads((pilot.SUITE / name).read_text())}
    rows = [json.loads(line) for line in file.read_text().splitlines()]
    for row in rows:
        log = file.parent / "logs" / f"{row.get('pair')}-{row.get('run')}-r{row.get('rep')}.jsonl"
        if row.get("run") and log.exists() and row["pair"] in pairs:
            pair = pairs[row["pair"]]
            row |= first_command(log, pair["command"], pair["right"])
    file.write_text("".join(json.dumps(r) + "\n" for r in rows))
    for row in rows:
        if row.get("run"):
            print(row["pair"], row["run"], row["rep"], row.get("right_first"),
                  row.get("tries"), (row.get("first_cmd") or "")[:60])  # fmt: skip


def main() -> None:
    if len(sys.argv) > 2 and sys.argv[1] == "score":
        score(Path(sys.argv[2]))
        return
    pilot_mode = "--pilot" in sys.argv
    if pilot_mode:
        sys.argv.remove("--pilot")
        sys.argv += ["--cold-only"]
        real_pairs = mem.pairs
        mem.pairs = lambda: [{**p, "t2": p["t1"]} for p in real_pairs()]
    if "--pairs" not in sys.argv:
        sys.argv += ["--pairs", "pairs_capture4.json"]
    cap.imp.json.dumps = _with_post_tool_hook  # type: ignore[assignment]
    cap.CAPTURE2_CHECKS["CMD"] = lambda diff: ("n/a", "scored from the log")
    cap.main()


if __name__ == "__main__":
    main()
