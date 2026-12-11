"""Deterministic language detection from file names.

Detection is by exact filename first, then by extension. It is intentionally simple
and predictable; ambiguous extensions are resolved to one documented choice
(e.g. ``.h`` → ``c``). Language ids are lowercase and stable — they are stored.
"""

from __future__ import annotations

from pathlib import PurePosixPath

_BY_FILENAME: dict[str, str] = {
    "Dockerfile": "dockerfile",
    "Containerfile": "dockerfile",
    "Makefile": "make",
    "GNUmakefile": "make",
    "CMakeLists.txt": "cmake",
    "Gemfile": "ruby",
    "Rakefile": "ruby",
    "Jenkinsfile": "groovy",
    "BUILD": "starlark",
    "BUILD.bazel": "starlark",
    "WORKSPACE": "starlark",
}

_BY_EXTENSION: dict[str, str] = {
    # General-purpose languages
    ".py": "python", ".pyi": "python",
    ".js": "javascript", ".mjs": "javascript", ".cjs": "javascript", ".jsx": "javascript",
    ".ts": "typescript", ".mts": "typescript", ".cts": "typescript", ".tsx": "typescript",
    ".go": "go",
    ".rs": "rust",
    ".java": "java",
    ".kt": "kotlin", ".kts": "kotlin",
    ".scala": "scala",
    ".swift": "swift",
    ".m": "objective-c", ".mm": "objective-c",
    ".c": "c", ".h": "c",
    ".cc": "cpp", ".cpp": "cpp", ".cxx": "cpp", ".hpp": "cpp", ".hh": "cpp", ".hxx": "cpp",
    ".cs": "csharp",
    ".rb": "ruby",
    ".php": "php",
    ".dart": "dart",
    ".lua": "lua",
    ".r": "r", ".R": "r",
    ".ex": "elixir", ".exs": "elixir",
    ".erl": "erlang",
    ".hs": "haskell",
    ".clj": "clojure", ".cljs": "clojure",
    ".zig": "zig",
    ".groovy": "groovy", ".gradle": "groovy",
    ".pl": "perl",
    ".sh": "shell", ".bash": "shell", ".zsh": "shell",
    ".ps1": "powershell",
    ".sql": "sql",
    ".proto": "protobuf",
    ".graphql": "graphql", ".gql": "graphql",
    ".tf": "terraform",
    ".glsl": "glsl", ".frag": "glsl", ".vert": "glsl",
    ".gn": "gn", ".gni": "gn",
    # Web / UI
    ".html": "html", ".htm": "html",
    ".css": "css", ".scss": "scss", ".sass": "scss", ".less": "less",
    ".vue": "vue",
    ".svelte": "svelte",
    # Docs and configuration
    ".md": "markdown", ".mdx": "markdown",
    ".rst": "restructuredtext",
    ".json": "json", ".jsonc": "json",
    ".yaml": "yaml", ".yml": "yaml",
    ".toml": "toml",
    ".xml": "xml", ".plist": "xml", ".storyboard": "xml", ".xib": "xml",
    ".properties": "properties",
    ".txt": "text",
    ".ini": "ini", ".cfg": "ini",
}  # fmt: skip


def detect_language(path: str) -> str | None:
    """Return a language id for a POSIX relative path, or None if unrecognised."""
    name = PurePosixPath(path).name
    if name in _BY_FILENAME:
        return _BY_FILENAME[name]
    suffix = PurePosixPath(name).suffix
    if not suffix:
        return None
    return _BY_EXTENSION.get(suffix) or _BY_EXTENSION.get(suffix.lower())
