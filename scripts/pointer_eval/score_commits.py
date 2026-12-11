# ruff: noqa  (measurement script; see README.md)
"""Score pointer strategies on commits.py output, against the files each commit
changed. Every strategy names at most 5 pointers (the briefing's MAX_CODE).

    python3 scripts/pointer_eval/score_commits.py FILE.json [FILE.json ...]
"""

import json
import re
import statistics as st
import sys

K = 5
NOISE = re.compile(
    r"(^|/)(seeds?|dummy|fixtures?|mocks?|migrations?|__mocks__|testdata)(/|_|\.|$)"
    r"|(^|/)\w*(seed|dummy|fixture)\w*\.",
    re.I,
)


def uniq(paths):
    out = []
    for p in paths:
        if p and p not in out:
            out.append(p)
    return out


def strategies(t):
    code = [h["path"] for h in t["code"]]
    files = [h["path"] for h in t["files"]]
    related = [r["path"] for r in t["related"] if not r["is_test"]]
    clean = [p for p in code if not NOISE.search(p)]
    return {
        "current: top 5 symbols": code[:K],
        "one per file (symbols)": uniq(code)[:K],
        "top 5 file hits": files[:K],
        "files then symbols": uniq(files[:3] + code)[:K],
        "symbols then files": uniq(uniq(code)[:3] + files)[:K],
        "noise paths dropped": uniq(clean)[:K],
        "3 files + 2 related": uniq(uniq(code)[:3] + related)[:K],
        "one per file, top 3": uniq(code)[:3],
        "files then symbols, same #files": uniq(files[:3] + code)[: len(uniq(code[:K]))],
    }


def score(tasks):
    rows = {}
    for t in tasks:
        changed = set(t["changed"])
        for name, ptrs in strategies(t).items():
            files = set(ptrs)
            r = rows.setdefault(name, {"n": [], "prec": [], "rec": [], "any": []})
            r["n"].append(len(files))
            if files:
                r["prec"].append(len(files & changed) / len(files))
            r["rec"].append(len(files & changed) / len(changed))
            r["any"].append(bool(files & changed))
    return rows


def main():
    for path in sys.argv[1:]:
        data = json.load(open(path))
        tasks = data["tasks"]
        print(
            f"\n== {data['repo']} ({len(tasks)} commits, median {st.median(len(t['changed']) for t in tasks)} files changed)"
        )
        print(f"{'strategy':26} files  precision  recall  any-hit")
        for name, r in score(tasks).items():
            m = lambda xs: 100 * st.mean(xs) if xs else 0
            print(
                f"{name:26} {st.mean(r['n']):4.1f}   {m(r['prec']):6.1f}%  {m(r['rec']):5.1f}%  {m(r['any']):5.1f}%"
            )


if __name__ == "__main__":
    main()
