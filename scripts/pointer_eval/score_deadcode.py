# ruff: noqa  (measurement script; see README.md)
"""Score dead-code demotion variants on deadcode.py output. At most 5 pointers each,
grouped by file as the briefing does; truth = files the commit changed.

    python3 scripts/pointer_eval/score_deadcode.py FILE.json [FILE.json ...]
"""
import json, sys

K = 5


def files(hits):
    out = []
    for h in hits[:K]:
        if h["path"] not in out:
            out.append(h["path"])
    return out


def variant(code, factor):
    if factor is None:
        return code
    if factor == 0:
        return [h for h in code if h["referenced"]]
    return sorted(code, key=lambda h: -h["score"] * (1 if h["referenced"] else factor))


def score(tasks, factor):
    named = right = truth = hit1 = 0
    for t in tasks:
        f = files(variant(t["code"], factor))
        ch = set(t["changed"])
        r = len(set(f) & ch)
        named += len(f); right += r; truth += len(ch); hit1 += r > 0
    n = len(tasks)
    return named / n, right / max(named, 1), right / truth, hit1 / n


def main():
    tasks = []
    for p in sys.argv[1:]:
        tasks += json.load(open(p))["tasks"]
    top = [h for t in tasks for h in t["code"][:K]]
    print(f"{len(tasks)} tasks; unreferenced among current top-5 hits: "
          f"{sum(not h['referenced'] for h in top)}/{len(top)}")
    print("variant                files  precision  recall  >=1 right")
    for name, f in [("current", None), ("unreferenced x0.7", 0.7), ("unreferenced x0.5", 0.5),
                    ("unreferenced x0.3", 0.3), ("unreferenced dropped", 0)]:
        a, b, c, d = score(tasks, f)
        print(f"{name:22} {a:5.2f}  {b:8.1%}  {c:6.1%}  {d:8.1%}")


main()
