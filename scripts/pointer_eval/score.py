# ruff: noqa  (one-off measurement script, kept as run; see README.md)
import collections
import json
import statistics as st
import sys

d = json.load(open(sys.argv[1]))


def uniq(hits):
    seen, out = set(), []
    for h in hits:
        if h["path"] not in seen:
            seen.add(h["path"])
            out.append(h)
    return out


rules = {
    "current: top 5": lambda h: h[:5],
    "top 3": lambda h: h[:3],
    "top 1": lambda h: h[:1],
    "top 5, one per file": lambda h: uniq(h[:5]),
    ">=0.9 x top (max 5)": lambda h: [x for x in h[:5] if x["score"] >= 0.9 * h[0]["score"]],
    ">=0.75 x top (max 5)": lambda h: [x for x in h[:5] if x["score"] >= 0.75 * h[0]["score"]],
    ">=0.5 x top (max 5)": lambda h: [x for x in h[:5] if x["score"] >= 0.5 * h[0]["score"]],
    "none": lambda h: [],
}
print(
    "score spread per task (top, 5th):",
    [
        (round(v["hits"][0]["score"], 2), round(v["hits"][4]["score"], 2))
        for v in list(d.values())[:6]
    ],
)
print(f"{'rule':24} ptrs  prec(edit) prec(read|edit) recall(edit)  majority-edit prec/recall")
for name, f in rules.items():
    n = []
    pe = []
    pr = []
    rc = []
    mp = []
    mr = []
    for t, v in d.items():
        ptr = {h["path"] for h in f(v["hits"])}
        cnt = collections.Counter(p for r in v["runs"] for p in r["edited"])
        major = {p for p, c in cnt.items() if c >= len(v["runs"]) / 2}
        n.append(len(ptr))
        if ptr:
            mp.append(len(ptr & major) / len(ptr))
        if major:
            mr.append(len(ptr & major) / len(major))
        for r in v["runs"]:
            ed, rd = set(r["edited"]), set(r["read"]) | set(r["edited"])
            if ptr:
                pe.append(len(ptr & ed) / len(ptr))
                pr.append(len(ptr & rd) / len(ptr))
            if ed:
                rc.append(len(ptr & ed) / len(ed))
    m = lambda x: f"{100 * st.mean(x):5.1f}%" if x else "   - "
    print(f"{name:24} {st.mean(n):4.1f}  {m(pe)}     {m(pr)}      {m(rc)}        {m(mp)} / {m(mr)}")
