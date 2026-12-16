# ruff: noqa  (measurement script; see README.md)
"""Re-rank recorded 30-hit pools (deadcode.py / final-*.json) and score the top 5 files.

Variants (ADR 0102, plan LAYERS_PLAN.md):
- current: the recorded order.
- path: score x (1 + A * task words found in the hit's path segments).
- spread: at most M of the 5 pointers from one area (first two path parts).
- path+spread: both.

    python3 scripts/pointer_eval/score_layers.py FILE.json [FILE.json ...]
"""
import json, re, sys

K = 5
STOP = {"a", "an", "the", "to", "of", "in", "on", "for", "and", "or", "with", "add", "fix",
        "feat", "chore", "refactor", "update", "use", "make", "from", "by", "is", "be", "it",
        "new", "when", "not", "remove", "support", "change", "into", "as", "at", "this", "that",
        "test", "tests", "src", "app", "apps", "lib", "core", "index", "packages"}


def words(text):
    parts = re.findall(r"[A-Za-z][a-z]+|[A-Z]+(?![a-z])|\d+", text)
    return {p.lower() for p in parts if len(p) > 2} - STOP


def stem(w):
    for suf in ("ies", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)] + ("y" if suf == "ies" else "")
    return w


def area(path):
    return "/".join(path.split("/")[:2])


def files(hits):
    out = []
    for h in hits:
        if h["path"] not in out:
            out.append(h["path"])
        if len(out) == K:
            break
    return out


def path_boost(task, code, a):
    tw = {stem(w) for w in words(task)}
    def bonus(h):
        pw = {stem(w) for w in words(h["path"].rsplit(".", 1)[0])}
        return 1 + a * len(tw & pw)
    return sorted(code, key=lambda h: -h["score"] * bonus(h))


def spread(code, m):
    """The first 5 hits, skipping a hit whose area already has m files among them."""
    picked, per, seen = [], {}, set()
    for h in code:
        ar = area(h["path"])
        if h["path"] not in seen:
            if per.get(ar, 0) >= m:
                continue
            per[ar] = per.get(ar, 0) + 1
            seen.add(h["path"])
        picked.append(h)
        if len(picked) == K:
            break
    return picked


def variant(t, name, a=0.3, m=3):
    code = t["code"]
    if name == "current":
        return files(code[:K])  # the briefing takes the top 5 hits
    if name == "path":
        return files(path_boost(t["task"], code, a)[:K])
    if name == "spread":
        return files(spread(code, m))
    return files(spread(path_boost(t["task"], code, a), m))


def score(tasks, *args, **kw):
    named = right = truth = hit1 = 0
    for t in tasks:
        f = variant(t, *args, **kw)
        ch = set(t["changed"])
        r = len(set(f) & ch)
        named += len(f); right += r; truth += len(ch); hit1 += r > 0
    n = len(tasks)
    return named / n, right / max(named, 1), right / truth, hit1 / n


def main():
    tasks = []
    for p in sys.argv[1:]:
        tasks += json.load(open(p))["tasks"]
    print(f"{len(tasks)} tasks")
    print("variant                 files  precision  recall  >=1 right")
    rows = [("current", {}),
            *[(f"path a={a}", {"a": a}) for a in (0.15, 0.3, 0.6)],
            *[(f"spread m={m}", {"m": m}) for m in (2, 3)],
            *[(f"path+spread a={a} m={m}", {"a": a, "m": m}) for a in (0.3, 0.6) for m in (2, 3)]]
    for label, kw in rows:
        name = label.split()[0]
        a, b, c, d = score(tasks, name, **kw)
        print(f"{label:23} {a:5.2f}  {b:8.1%}  {c:6.1%}  {d:8.1%}")


main()
