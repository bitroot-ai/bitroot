from __future__ import annotations

from pathlib import Path

import pytest

from bitroot.config import Settings
from bitroot.core import Core
from bitroot.domain.errors import InvalidPathError, ProjectConflictError, ProjectNotFoundError
from bitroot.domain.models import IndexState


def test_init_registers_project(core: Core, repo: Path) -> None:
    result = core.projects.init_project(repo)
    assert result.created
    assert result.project.name == "sample-repo"
    assert result.project.root_path == repo.resolve()
    assert result.project.created_at.tzinfo is not None


def test_init_is_idempotent(core: Core, repo: Path) -> None:
    first = core.projects.init_project(repo)
    second = core.projects.init_project(repo)
    assert not second.created
    assert second.project.id == first.project.id
    assert len(core.projects.list_projects()) == 1


def test_init_accepts_custom_name(core: Core, repo: Path) -> None:
    assert core.projects.init_project(repo, name="  Payments  ").project.name == "Payments"


def test_init_rejects_blank_name(core: Core, repo: Path) -> None:
    with pytest.raises(InvalidPathError):
        core.projects.init_project(repo, name="   ")


def test_init_rejects_missing_path(core: Core, tmp_path: Path) -> None:
    with pytest.raises(InvalidPathError):
        core.projects.init_project(tmp_path / "does-not-exist")


def test_init_rejects_file_path(core: Core, repo: Path) -> None:
    with pytest.raises(InvalidPathError):
        core.projects.init_project(repo / "src" / "main.py")


def test_init_rejects_project_nested_inside_existing(core: Core, repo: Path) -> None:
    core.projects.init_project(repo)
    with pytest.raises(ProjectConflictError, match="inside"):
        core.projects.init_project(repo / "src")


def test_init_rejects_project_containing_existing(core: Core, repo: Path) -> None:
    core.projects.init_project(repo / "src")
    with pytest.raises(ProjectConflictError, match="contains"):
        core.projects.init_project(repo)


def test_sibling_with_shared_prefix_is_not_nested(core: Core, tmp_path: Path) -> None:
    (tmp_path / "app").mkdir()
    (tmp_path / "app-web").mkdir()
    core.projects.init_project(tmp_path / "app")
    assert core.projects.init_project(tmp_path / "app-web").created


def test_symlinked_path_resolves_to_same_project(core: Core, repo: Path, tmp_path: Path) -> None:
    link = tmp_path / "link-to-repo"
    link.symlink_to(repo, target_is_directory=True)
    first = core.projects.init_project(repo)
    assert core.projects.init_project(link).project.id == first.project.id


def test_status_found_from_subdirectory(core: Core, repo: Path) -> None:
    created = core.projects.init_project(repo).project
    status = core.index.get_status(repo / "src")
    assert status.project.id == created.id
    assert status.index_state is IndexState.NEVER_INDEXED


def test_status_found_from_file_path(core: Core, repo: Path) -> None:
    created = core.projects.init_project(repo).project
    assert core.index.get_status(repo / "src" / "main.py").project.id == created.id


def test_status_without_project_raises(core: Core, repo: Path) -> None:
    with pytest.raises(ProjectNotFoundError):
        core.index.get_status(repo)


def test_projects_persist_across_sessions(bitroot_home: Path, repo: Path) -> None:
    settings = Settings(home=bitroot_home)
    with Core.open(settings) as c:
        project_id = c.projects.init_project(repo).project.id
    with Core.open(settings) as c:
        restored = c.index.get_status(repo).project
    assert restored.id == project_id
    assert restored.root_path == repo.resolve()


def test_repository_get_by_id_and_duplicate_insert(core: Core, repo: Path) -> None:
    from bitroot.storage.projects import ProjectRepository

    project = core.projects.init_project(repo).project
    repository = ProjectRepository(core._conn)
    assert repository.get(project.id) == project
    assert repository.get("missing") is None
    with pytest.raises(ProjectConflictError):
        repository.add(project)
