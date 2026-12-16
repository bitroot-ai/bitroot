# ruff: noqa  (measurement script; see README.md)
"""Confidence cutoff for briefing pointers (plan GATE_PLAN.md): of the top 5 hits, keep
those scoring at least R x the top hit's score. Scores recorded pools (final-*.json).

    python3 scripts/pointer_eval/score_gate.py FILE.json [FILE.json ...]
"""
import json, sys

K = 5


def files(hits):
    out = []
    for h in hits:
        if h["path"] not in out:
            out.append(h["path"])
    return out


def gate(code, r):
    top = code[:K]
    if not top:
        return []
    return [h for h in top if h["score"] >= r * top[0]["score"]]


def score(tasks, r):
    named = right = truth = hit1 = wrong_only = 0
    for t in tasks:
        f = files(gate(t["code"], r))
        ch = set(t["changed"])
        k = len(set(f) & ch)
        named += len(f); right += k; truth += len(ch); hit1 += k > 0
        wrong_only += bool(f) and k == 0
    n = len(tasks)
    return named / n, right / max(named, 1), right / truth, hit1 / n, wrong_only / n


def main():
    tasks = []
    for p in sys.argv[1:]:
        tasks += json.load(open(p))["tasks"]
    print(f"{len(tasks)} tasks")
    print("cutoff  files  precision  recall  >=1 right  all wrong")
    for r in (0.0, 0.5, 0.6, 0.7, 0.8, 0.9):
        a, b, c, d, e = score(tasks, r)
        print(f"{r:5.1f}  {a:5.2f}  {b:8.1%}  {c:6.1%}  {d:8.1%}  {e:8.1%}")


main()
