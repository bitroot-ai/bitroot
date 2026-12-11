# ruff: noqa  (one-off measurement script, kept as run; see README.md)
"""Replay first briefings' code hits (with scores) for the 16 tasks on the current
code, and collect the files agents edited/read in the recorded 10-rule runs."""

import glob
import json
import re
import sys
from pathlib import Path

R = Path("~/Downloads/BitRoot").expanduser()
sys.path[:0] = [
    str(Path(__file__).resolve().parent),
    str(R / "scripts"),
    str(R / "scripts/real_eval"),
]
import real_eval as pilot
import real_eval_import as imp

from bitroot.config import Settings
from bitroot.core import Core
from bitroot.domain.history import Interface

W = Path(sys.argv[1])
LOGS = Path("~/.cache/bitroot-eval/full/logs").expanduser()
rules = imp.load_rules()["small"]
out = {}
for repo in ("plane", "bitroot"):
    tree, home = W / repo / "tree", W / repo / "home"
    if not (home / "done").exists():
        pilot.clone(repo, tree)
        pilot.setup_bitroot(home, tree, rules[repo])
        (home / "done").write_text("1")
    with Core.open(Settings(home=home)) as core:
        for t in (
            t for t in json.load(open(R / "scripts/real_eval/tasks_full.json")) if t["repo"] == repo
        ):
            pkg = core.brief(
                tree,
                pilot.PROMPT.format(task=t["task"]),
                Interface.HOOK,
                record=False,
                max_code=10,
                max_memories=8,
                max_related=0,
            )
            hits = [
                {"path": h.path, "score": h.score, "line": h.start_line, "title": h.title}
                for h in pkg.code
            ]
            out[t["id"]] = {"hits": hits, "runs": []}


def files(log):
    ed, rd = set(), set()
    for line in open(log, errors="ignore"):
        try:
            e = json.loads(line)
        except Exception:
            continue
        if e.get("type") != "assistant":
            continue
        for c in e.get("message", {}).get("content", []):
            if c.get("type") != "tool_use":
                continue
            p = c.get("input", {}).get("file_path") or ""
            m = re.search(r"/trees/[^/]+/(.*)", p)
            if not m:
                continue
            (ed if c["name"] in ("Edit", "Write") else rd if c["name"] == "Read" else set()).add(
                m.group(1)
            )
    return ed, rd


for f in sorted(glob.glob(str(LOGS / "*-claude-*-r[0-9].jsonl"))):
    name = Path(f).stem
    task = next((t for t in out if name.startswith(t + "-claude-")), None)
    if task:
        ed, rd = files(f)
        out[task]["runs"].append(
            {
                "cond": name.split("-claude-")[1].split("-r")[0],
                "edited": sorted(ed),
                "read": sorted(rd),
            }
        )
json.dump(out, open(W / "full-filtered.json", "w"), indent=1)
print({t: (len(v["hits"]), len(v["runs"])) for t, v in out.items()})
