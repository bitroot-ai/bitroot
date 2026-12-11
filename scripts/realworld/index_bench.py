"""Clone the pinned repositories and measure Bitroot's indexing of each (Milestone 2).

    python scripts/realworld/index_bench.py clone          # shallow clone at pinned commits
    python scripts/realworld/index_bench.py index [NAME…]  # fresh BITROOT_HOME per repo

Clones never run any repository code (hooks disabled, LFS smudge off). Results go to
docs/benchmarks/realworld-index.json (one entry per repository, overwritten).
"""

from __future__ import annotations

import shutil
import sqlite3
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BENCH, RW_ROOT, du_kb, git, home, repo_path, repos, run, run_json, write_json

DEPTH = 60  # enough history for the change-impact commits and git-history features


def clone() -> None:
    for r in repos():
        dest = repo_path(r["name"])
        if dest.exists():
            head = git(r["name"], "rev-parse", "HEAD").strip()
            print(r["name"], "present at", head, "(pinned", r["commit"] + ")")
            continue
        dest.mkdir(parents=True)
        env = {"GIT_LFS_SKIP_SMUDGE": "1", "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"}
        for args in (
            ["init", "-q"],
            ["remote", "add", "origin", r["url"] + ".git"],
            ["fetch", "-q", f"--depth={DEPTH}", "origin", r["commit"]],
            ["-c", "core.hooksPath=/dev/null", "checkout", "-q", "FETCH_HEAD"],
        ):
            subprocess.run(["git", "-C", str(dest), *args], check=True, env=env)
        print(r["name"], "cloned at", r["commit"])


def db_stats(db: Path, root: Path, name: str) -> dict[str, Any]:
    con = sqlite3.connect(db)
    q = lambda sql, *a: con.execute(sql, a).fetchall()  # noqa: E731
    files = q("SELECT path, language, parse_status, parse_error FROM files")
    by_lang = Counter(lang or "unknown" for _, lang, _, _ in files)
    parse = Counter(f"{lang}:{st or 'not-parsed'}" for _, lang, st, _ in files)
    parsed_langs = sorted({lang for _, lang, st, _ in files if st})
    unsupported = Counter(lang or "unknown" for _, lang, st, _ in files if not st)
    errors = [(p, e) for p, _, st, e in files if st in ("failed", "partial")][:15]
    sym_lang = Counter(
        lang
        for (lang,) in q("SELECT f.language FROM symbols s JOIN files f USING (project_id, path)")
    )
    sym_kind = Counter(k for (k,) in q("SELECT kind FROM symbols"))
    dup_syms = q(
        "SELECT path, qualified_name, start_line, COUNT(*) c FROM symbols "
        "GROUP BY path, qualified_name, start_line HAVING c > 1 LIMIT 10"
    )
    rel = Counter(f"{k}:{res}" for k, res in q("SELECT kind, resolution FROM relationships"))
    routes = q("SELECT COUNT(*) FROM http_routes")[0][0]
    imports = q("SELECT COUNT(*) FROM imports")[0][0]
    # Completeness: git's tracked files vs what Bitroot stored.
    tracked = set(git(name, "ls-files").splitlines())
    stored = {p for p, _, _, _ in files}
    missing = sorted(tracked - stored)
    extra = sorted(stored - tracked)
    missing_ext = Counter(Path(p).suffix.lower() or Path(p).name for p in missing)
    # Files on disk Bitroot stored whose bytes no longer exist (should be none).
    gone = [p for p in stored if not (root / p).exists()][:10]
    con.close()
    return {
        "files_stored": len(files),
        "git_tracked": len(tracked),
        "tracked_not_stored": len(missing),
        "tracked_not_stored_by_ext": dict(missing_ext.most_common(15)),
        "tracked_not_stored_sample": missing[:15],
        "stored_not_tracked": extra[:15],
        "stored_missing_on_disk": gone,
        "languages": dict(by_lang.most_common()),
        "parse_status": dict(sorted(parse.items())),
        "parsed_languages": parsed_langs,
        "not_parsed_by_language": dict(unsupported.most_common(12)),
        "parse_errors_sample": errors,
        "symbols_by_language": dict(sym_lang.most_common()),
        "symbols_by_kind": dict(sym_kind.most_common()),
        "symbols": sum(sym_kind.values()),
        "imports": imports,
        "duplicate_symbols_sample": dup_syms,
        "relationships": dict(sorted(rel.items())),
        "http_routes": routes,
    }


def index(names: list[str]) -> None:
    from common import HOME_TAG

    out_path = BENCH / f"realworld-index{HOME_TAG}.json"
    results: dict[str, Any] = {}
    if out_path.exists():
        import json

        results = json.loads(out_path.read_text())
    for r in repos():
        name = r["name"]
        if names and name not in names:
            continue
        root, h = repo_path(name), home(name)
        if h.exists():
            shutil.rmtree(h)
        h.mkdir(parents=True)
        head = git(name, "rev-parse", "HEAD").strip()
        assert head == r["commit"], (name, head)
        run(["init", str(root)], name)
        first = run(["index", str(root), "--json"], name, timed=True)
        import json

        run1 = json.loads(first["stdout"])
        disk_after_index = du_kb(h)
        second = run(["index", str(root), "--json"], name, timed=True)
        run2 = json.loads(second["stdout"])
        full = run(["index", str(root), "--full", "--json"], name, timed=True)
        status = run_json(["status", str(root)], name)
        doctor = run(["doctor", str(root), "--json"], name, check=False)
        results[name] = {
            "commit": head,
            "repo_kb_without_git": du_kb(root) - du_kb(root / ".git"),
            "initial_index": {
                "wall_s": first["wall_s"],
                "max_rss_mb": first["max_rss_mb"],
                "changes": run1["changes"],
                "parsing": run1["parsing"],
                "skipped": run1["skipped"],
                "status": run1["status"],
            },
            "noop_reindex": {
                "wall_s": second["wall_s"],
                "max_rss_mb": second["max_rss_mb"],
                "changes": run2["changes"],
            },
            "full_reindex": {"wall_s": full["wall_s"], "max_rss_mb": full["max_rss_mb"]},
            "home_kb_after_index": disk_after_index,
            "home_kb_final": du_kb(h),
            "status_counts": {k: status.get(k) for k in status if k.endswith("_count")},
            "doctor_exit": doctor["code"],
            "doctor": doctor["stdout"][-3000:],
            "db": db_stats(h / "bitroot.db", root, name),
        }
        print(name, results[name]["initial_index"], results[name]["db"]["symbols"], "symbols")
        write_json(out_path, results)
    print("wrote", out_path, "(homes under", RW_ROOT / "homes", ")")


if __name__ == "__main__":
    cmd, *rest = sys.argv[1:] or ["index"]
    {"clone": lambda: clone(), "index": lambda: index(rest)}[cmd]()
