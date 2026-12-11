# ruff: noqa  (one-off measurement script, kept as run; see README.md)
# Simulate: code (and file) search gets the task with generic task words removed.
import bitroot.services.search as s
from bitroot.domain.search import _PATH_TOKEN, _STOPWORDS, _TASK_WORDS, _TOKEN

orig = s.SearchService._search_project


def code_query(task):
    paths = _PATH_TOKEN.findall(task)
    kept = [
        m.group(0)
        for m in _TOKEN.finditer(_PATH_TOKEN.sub(" ", task))
        if m.group(0).lower() not in _TASK_WORDS | _STOPWORDS
    ]
    return " ".join([*paths, *kept]) or task


def patched(self, project, task, kinds, limit, *a, **k):
    return orig(self, project, code_query(task), kinds, limit, *a, **k)


s.SearchService._search_project = patched
