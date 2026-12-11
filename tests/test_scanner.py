from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from bitroot.domain.errors import InvalidPathError
from bitroot.scanner import ScanOptions, scan_repository
from bitroot.scanner.languages import detect_language
from bitroot.scanner.rules import exclusion_reason

requires_git = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")


def write(root: Path, rel: str, content: str | bytes = "x\n") -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content)
    return path


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    """A small repository exercising every inclusion and exclusion rule."""
    root = tmp_path / "proj"
    write(root, "README.md", "# Proj\n")
    write(root, "src/app.py", "def main():\n    pass\n")
    write(root, "src/web/index.tsx", "export {}\n")
    write(root, "Dockerfile", "FROM python\n")
    write(root, "notes", "no extension\n")
    write(root, "node_modules/lib/index.js", "module.exports = 1\n")
    write(root, "src/__pycache__/app.cpython-313.pyc", b"\x00\x01")
    write(root, "package-lock.json", "{}\n")
    write(root, "static/app.min.js", "minified\n")
    write(root, "assets/logo.png", b"\x89PNG\r\n\x1a\n\x00\x00")
    write(root, "data/huge.txt", "a" * 2048)
    write(root, ".gitignore", "*.log\nsecrets/\n")
    write(root, "debug.log", "noise\n")
    write(root, "secrets/key.txt", "do-not-index\n")
    return root


def paths(root: Path, **kwargs: object) -> list[str]:
    options = ScanOptions(max_file_bytes=1024, **kwargs)  # type: ignore[arg-type]
    return [f.path for f in scan_repository(root, options).files]


SKIPPED = {"binary": 1, "generated": 2, "too_large": 1}
EXPECTED = [".gitignore", "Dockerfile", "README.md", "notes", "src/app.py", "src/web/index.tsx"]


def test_filesystem_scan_applies_gitignore_and_builtin_rules(tree: Path) -> None:
    result = scan_repository(tree, ScanOptions(max_file_bytes=1024, use_git=False))
    assert result.source == "filesystem"
    assert [f.path for f in result.files] == EXPECTED
    assert result.skipped == SKIPPED


@requires_git
def test_git_scan_matches_filesystem_scan(tree: Path) -> None:
    git(tree, "init", "-q")
    git(tree, "add", "src/app.py")  # mix of tracked and untracked files
    result = scan_repository(tree, ScanOptions(max_file_bytes=1024))
    assert result.source == "git"
    assert [f.path for f in result.files] == EXPECTED
    assert result.skipped == SKIPPED


@requires_git
def test_git_scan_omits_tracked_file_deleted_from_worktree(tree: Path) -> None:
    git(tree, "init", "-q")
    git(tree, "add", "README.md")
    (tree / "README.md").unlink()
    assert "README.md" not in paths(tree)


def test_fingerprint_fields(tree: Path) -> None:
    files = {f.path: f for f in scan_repository(tree, ScanOptions(use_git=False)).files}
    app = files["src/app.py"]
    data = (tree / "src/app.py").read_bytes()
    assert app.content_hash == hashlib.sha256(data).hexdigest()
    assert app.size_bytes == len(data)
    assert app.language == "python"
    assert app.mtime_ns == 0  # just written: too recent for its timestamp to be trusted
    assert files["notes"].language is None
    assert files["Dockerfile"].language == "dockerfile"


def test_nested_gitignore_and_negation(tmp_path: Path) -> None:
    root = tmp_path / "proj"
    write(root, ".gitignore", "*.gen.py\n")
    write(root, "a/x.gen.py")
    write(root, "b/.gitignore", "!keep.gen.py\nlocal/\n")
    write(root, "b/keep.gen.py")
    write(root, "b/drop.gen.py")
    write(root, "b/local/thing.py")
    write(root, "c/local/thing.py")  # b's rule must not leak into c
    assert paths(root, use_git=False) == [
        ".gitignore",
        "b/.gitignore",
        "b/keep.gen.py",
        "c/local/thing.py",
    ]


def test_symlinks_are_never_followed(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    write(outside, "secret.py", "TOKEN = 1\n")
    root = tmp_path / "proj"
    write(root, "main.py")
    (root / "linked_dir").symlink_to(outside, target_is_directory=True)
    (root / "linked_file.py").symlink_to(outside / "secret.py")
    result = scan_repository(root, ScanOptions(use_git=False))
    assert [f.path for f in result.files] == ["main.py"]
    assert result.skipped == {"symlink": 1}


def test_missing_root_is_an_error_not_an_empty_scan(tmp_path: Path) -> None:
    with pytest.raises(InvalidPathError):
        scan_repository(tmp_path / "unmounted")


def test_scan_is_deterministic(tree: Path) -> None:
    opts = ScanOptions(use_git=False)
    assert scan_repository(tree, opts) == scan_repository(tree, opts)


@pytest.mark.parametrize(
    ("path", "language"),
    [
        ("a/b.py", "python"),
        ("x.TSX", "typescript"),
        ("lib.h", "c"),
        ("Makefile", "make"),
        ("sub/Dockerfile", "dockerfile"),
        ("LICENSE", None),
        ("archive.unknownext", None),
    ],
)
def test_detect_language(path: str, language: str | None) -> None:
    assert detect_language(path) == language


@pytest.mark.parametrize(
    ("path", "reason"),
    [
        ("node_modules/x/index.js", "excluded"),
        ("pkg/mylib.egg-info/PKG-INFO", "excluded"),
        ("deep/.venv/lib/site.py", "excluded"),
        ("yarn.lock", "generated"),
        ("web/bundle.min.js", "generated"),
        ("src/build.py", None),  # only directories named "build" are excluded
        ("src/app.py", None),
    ],
)
def test_exclusion_reason(path: str, reason: str | None) -> None:
    assert exclusion_reason(path) == reason


def test_unchanged_files_are_not_read_again(tree: Path) -> None:
    old = 1_600_000_000_000_000_000  # 2020: well outside the racy window
    for path in tree.rglob("*"):
        if path.is_file():
            os.utime(path, ns=(old, old))
    first = {f.path: f for f in scan_repository(tree, ScanOptions(use_git=False)).files}
    assert first["src/app.py"].mtime_ns == old

    # Same size and time, different bytes: trusted, so the stored fingerprint is reused
    # (exactly git's rule). A real edit moves the time, which the next test covers.
    app = tree / "src/app.py"
    app.write_bytes(app.read_bytes().upper())
    os.utime(app, ns=(old, old))
    second = {f.path: f for f in scan_repository(tree, ScanOptions(use_git=False), first).files}
    assert second["src/app.py"] is first["src/app.py"]
    assert scan_repository(tree, ScanOptions(use_git=False)).files != list(first.values())


def test_racy_and_edited_files_are_read_again(tree: Path) -> None:
    first = {f.path: f for f in scan_repository(tree, ScanOptions(use_git=False)).files}
    assert first["src/app.py"].mtime_ns == 0  # racy: never trusted later
    app = tree / "src/app.py"
    app.write_bytes(app.read_bytes().upper())  # same size, maybe the same time tick
    second = {f.path: f for f in scan_repository(tree, ScanOptions(use_git=False), first).files}
    assert second["src/app.py"].content_hash == hashlib.sha256(app.read_bytes()).hexdigest()
    assert second["src/app.py"].content_hash != first["src/app.py"].content_hash


@pytest.fixture
def go_tree(tmp_path: Path) -> Path:
    """A Go module whose real packages use build-output names (ADR 0023)."""
    root = tmp_path / "goproj"
    write(root, "go.mod", "module example.com/goproj\n")
    write(root, "main.go", "package main\n")
    write(root, "internal/build/graph.go", "package build\n")
    write(root, "internal/build/graph_test.go", "package build\n")
    write(root, "internal/build/notes.md", "build notes\n")  # not Go: still excluded
    write(root, "cmd/out/out.go", "package out\n")
    write(root, "dist/app.js", "compiled\n")  # real build output
    write(root, "build/node_modules/x/x.go", "package x\n")  # hard-excluded wins
    write(root, "web/build/index.js", "compiled\n")
    return root


GO_EXPECTED = [
    "cmd/out/out.go",
    "go.mod",
    "internal/build/graph.go",
    "internal/build/graph_test.go",
    "main.go",
]


def test_go_sources_in_build_named_packages_are_kept(go_tree: Path) -> None:
    assert paths(go_tree, use_git=False) == GO_EXPECTED


@requires_git
def test_go_build_named_packages_agree_between_scan_modes(go_tree: Path) -> None:
    git(go_tree, "init", "-q")
    assert paths(go_tree) == GO_EXPECTED


def test_build_named_go_files_outside_a_module_stay_excluded(tmp_path: Path) -> None:
    root = tmp_path / "plain"
    write(root, "build/gen.go", "package gen\n")
    write(root, "app.py", "x = 1\n")
    assert paths(root, use_git=False) == ["app.py"]
    assert exclusion_reason("build/gen.go") == "excluded"
    assert exclusion_reason("build/gen.go", {""}) is None
    assert exclusion_reason("svc/build/gen.go", {"other"}) == "excluded"
