"""Built-in exclusion rules, applied on top of the repository's own .gitignore.

These remove dependency directories, build output, caches and generated files that
carry no first-party engineering knowledge. They apply identically whether files
were listed by git or by walking the filesystem, so both modes agree.
"""

from __future__ import annotations

from collections.abc import Collection
from enum import StrEnum
from pathlib import PurePosixPath


class SkipReason(StrEnum):
    EXCLUDED = "excluded"  # inside a dependency/build/cache dir (not counted as skipped)
    GENERATED = "generated"  # lockfile, minified bundle, compiled artefact
    BINARY = "binary"
    TOO_LARGE = "too_large"
    SYMLINK = "symlink"  # never followed: may point outside the project
    UNREADABLE = "unreadable"


EXCLUDED_DIR_NAMES: frozenset[str] = frozenset({
    # VCS and BitRoot itself
    ".git", ".hg", ".svn", ".bitroot",
    # Dependencies
    "node_modules", "bower_components", "vendor", "Pods", ".venv", "venv",
    # Build output
    "dist", "build", "target", "out", ".next", ".nuxt", ".svelte-kit", ".output",
    "DerivedData", ".gradle", ".terraform",
    # Caches and tooling state
    "__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".tox", ".nox",
    ".eggs", ".cache", ".turbo", ".parcel-cache", "coverage", "htmlcov", ".idea",
})  # fmt: skip

_EXCLUDED_DIR_SUFFIXES: tuple[str, ...] = (".egg-info",)

# Build-output names that Go projects also use for real packages (ADR 0023). Inside a
# Go module, ``.go`` files under them are kept: Go tooling never writes ``.go`` files
# as build output. Everything else under them stays excluded.
AMBIGUOUS_DIR_NAMES: frozenset[str] = frozenset({"build", "out", "target", "dist"})

GENERATED_FILE_NAMES: frozenset[str] = frozenset({
    "package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb",
    "poetry.lock", "uv.lock", "Pipfile.lock", "Cargo.lock", "Gemfile.lock",
    "composer.lock", "go.sum", "Podfile.lock", "pubspec.lock", ".DS_Store",
})  # fmt: skip

_GENERATED_SUFFIXES: tuple[str, ...] = (
    ".min.js", ".min.css", ".map", ".lockfile",
    ".pyc", ".pyo", ".class", ".o", ".a", ".so", ".dylib", ".dll", ".exe",
)  # fmt: skip


def is_excluded_dir(name: str) -> bool:
    return name in EXCLUDED_DIR_NAMES or name.endswith(_EXCLUDED_DIR_SUFFIXES)


def in_go_module(path: str, go_modules: Collection[str]) -> bool:
    """Whether ``path`` lies at or below a directory holding ``go.mod`` ("" = root)."""
    return any(m == "" or path == m or path.startswith(m + "/") for m in go_modules)


def keeps_go_source(path: str, go_modules: Collection[str]) -> bool:
    """A ``.go`` file whose only excluded ancestors are ambiguous names, inside a module."""
    parts = PurePosixPath(path).parts
    excluded = [p for p in parts[:-1] if is_excluded_dir(p)]
    return (
        path.endswith(".go")
        and bool(excluded)
        and all(p in AMBIGUOUS_DIR_NAMES for p in excluded)
        and in_go_module(path, go_modules)
    )


def exclusion_reason(path: str, go_modules: Collection[str] = ()) -> SkipReason | None:
    """Reason a POSIX relative file path is excluded by built-in rules, if any.
    ``go_modules``: project-relative directories that contain a ``go.mod``."""
    parts = PurePosixPath(path).parts
    if any(is_excluded_dir(part) for part in parts[:-1]) and not keeps_go_source(path, go_modules):
        return SkipReason.EXCLUDED
    name = parts[-1]
    if name in GENERATED_FILE_NAMES or name.endswith(_GENERATED_SUFFIXES):
        return SkipReason.GENERATED
    return None
