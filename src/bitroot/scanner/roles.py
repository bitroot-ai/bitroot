"""Deterministic file classification: what part a file plays in a repository.

Like language detection, this works from the path alone, so it is predictable and
needs no reading. Rules are checked in order; the first that applies wins:

    test    path conventions (tests/, __tests__/, test_x.py, x.test.ts, x_test.go…)
    docs    prose formats, docs/ folders, and README/LICENSE/CHANGELOG-style files
    config  data and build formats, dotfiles, and named build/tool configuration
    source  any other recognised programming or markup language
    other   everything else (unrecognised extensions)
"""

from __future__ import annotations

import re
from enum import StrEnum
from pathlib import PurePosixPath

from bitroot.domain.relationships import is_test_path


class FileRole(StrEnum):
    SOURCE = "source"
    TEST = "test"
    CONFIG = "config"
    DOCS = "docs"
    OTHER = "other"


_DOC_LANGUAGES = {"markdown", "restructuredtext", "text"}
_DOC_NAMES = re.compile(
    r"^(readme|license|licence|copying|changelog|changes|history|authors|contributors|"
    r"contributing|code_of_conduct|security|notice|todo)([._-].*)?$",
    re.IGNORECASE,
)
_DOC_DIRS = {"docs", "doc", "documentation"}
_CONFIG_LANGUAGES = {
    "json", "yaml", "toml", "ini", "properties", "xml", "dockerfile", "make", "cmake",
    "starlark", "terraform",
}  # fmt: skip
# Code files that configure tools rather than implement the product.
_CONFIG_CODE = re.compile(
    r"(^|/)("
    r"[^/]+\.config\.(js|cjs|mjs|ts|cts|mts)"  # vite.config.ts, jest.config.js…
    r"|\.[^/]+rc\.(js|cjs|mjs|ts)"  # .eslintrc.js, .prettierrc.cjs
    r"|setup\.py|conftest\.py|noxfile\.py|fabfile\.py|manage\.py"
    r"|gulpfile\.js|gruntfile\.js|webpack\.[^/]+\.js"
    r")$",
    re.IGNORECASE,
)


def file_role(path: str, language: str | None) -> FileRole:
    pure = PurePosixPath(path)
    if is_test_path(path):
        return FileRole.TEST
    if (
        language in _DOC_LANGUAGES
        or _DOC_NAMES.match(pure.name)
        or (
            _DOC_DIRS.intersection(p.lower() for p in pure.parts[:-1])
            and language in _DOC_LANGUAGES | {"html", None}
        )
    ):
        return FileRole.DOCS
    if (
        language in _CONFIG_LANGUAGES
        or pure.name.startswith(".")
        or _CONFIG_CODE.search(path)
        or (".github" in pure.parts[:-1])
    ):
        return FileRole.CONFIG
    if language is not None:
        return FileRole.SOURCE
    return FileRole.OTHER
