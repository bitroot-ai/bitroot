"""Index a project's working tree into the project structure store."""

from __future__ import annotations

import dataclasses
import hashlib
import logging
import os
import sqlite3
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from bitroot.domain.errors import InvalidInputError, InvalidPathError
from bitroot.domain.models import (
    FileChanges,
    IndexRun,
    IndexRunStatus,
    IndexState,
    ParsedFile,
    ParseStats,
    ParseStatus,
    Project,
    ProjectStatus,
    SourceFile,
    new_id,
    utc_now,
)
from bitroot.domain.search import file_words
from bitroot.parser import get_parser
from bitroot.scanner import SCANNER_VERSION, ScanOptions, ScanResult, scan_repository
from bitroot.scanner.roles import file_role
from bitroot.services.projects import ProjectService
from bitroot.services.relationships import RelationshipService
from bitroot.services.search_index import SearchIndexer
from bitroot.storage.database import transaction
from bitroot.storage.index import FileRepository, IndexRunRepository
from bitroot.storage.structure import ParseState, StructureRepository

Scanner = Callable[[Path, ScanOptions | None, Mapping[str, SourceFile] | None], ScanResult]


@dataclass(frozen=True, slots=True)
class FileDiff:
    added: list[SourceFile]
    modified: list[SourceFile]
    deleted: list[str]
    unchanged: list[SourceFile]

    def changes(self) -> FileChanges:
        return FileChanges(
            added=len(self.added),
            modified=len(self.modified),
            deleted=len(self.deleted),
            unchanged=len(self.unchanged),
        )


def diff_files(stored: Mapping[str, SourceFile], scanned: Sequence[SourceFile]) -> FileDiff:
    """Compare the stored snapshot with a fresh scan. Content identity is the hash."""
    added: list[SourceFile] = []
    modified: list[SourceFile] = []
    unchanged: list[SourceFile] = []
    seen: set[str] = set()
    for file in scanned:
        seen.add(file.path)
        previous = stored.get(file.path)
        if previous is None:
            added.append(file)
        elif (previous.content_hash, previous.language) != (file.content_hash, file.language):
            modified.append(file)
        else:
            unchanged.append(file)
    deleted = sorted(set(stored) - seen)
    return FileDiff(added=added, modified=modified, deleted=deleted, unchanged=unchanged)


# Languages whose words are indexed for search: code and prose people search by
# meaning. Data formats (JSON, YAML, lock files) would mostly add noise.
WORD_LANGUAGES = frozenset({"python", "typescript", "tsx", "javascript", "jsx", "markdown"})


@dataclass(frozen=True, slots=True)
class ParseWork:
    """Parsing results computed outside the write transaction, applied inside it."""

    parsed: list[tuple[SourceFile, ParsedFile, int]]  # (file, result, parser version)
    cleared: list[str]  # paths whose language no longer has a parser
    words: list[tuple[SourceFile, str]] = field(default_factory=list)  # (file, its words)
    words_cleared: list[str] = field(default_factory=list)  # language no longer indexed

    @property
    def empty(self) -> bool:
        return not (self.parsed or self.cleared or self.words or self.words_cleared)

    def stats(self) -> ParseStats:
        statuses = [result.status for _, result, _ in self.parsed]
        return ParseStats(
            parsed=statuses.count(ParseStatus.PARSED),
            partial=statuses.count(ParseStatus.PARTIAL),
            failed=statuses.count(ParseStatus.FAILED),
        )


def plan_parsing(
    root: Path,
    files: Sequence[SourceFile],
    states: Mapping[str, ParseState],
    word_hashes: Mapping[str, str] | None = None,
) -> ParseWork:
    """Parse, and read the words of, only files whose content (or parser version)
    changed since last time.

    Bytes are re-read and checked against the scanned hash, so stored structure and
    words always describe exactly the content recorded in the index. A file that
    changed after the scan is left for the next run (its structure is then reported
    as stale).
    """
    word_hashes = word_hashes or {}
    parsed: list[tuple[SourceFile, ParsedFile, int]] = []
    cleared: list[str] = []
    words: list[tuple[SourceFile, str]] = []
    words_cleared: list[str] = []
    for file in files:
        parser = get_parser(file.language)
        state = states.get(file.path)
        if parser is None and state is not None and state.status is not None:
            cleared.append(file.path)
        wants_words = file.language in WORD_LANGUAGES
        if not wants_words and file.path in word_hashes:
            words_cleared.append(file.path)
        needs_parse = parser is not None and not (
            state is not None
            and state.status is not None
            and state.parsed_hash == file.content_hash
            and state.parser_version == parser.version
        )
        needs_words = wants_words and word_hashes.get(file.path) != file.content_hash
        if not (needs_parse or needs_words):
            continue
        try:
            data = (root / file.path).read_bytes()
        except OSError:
            continue
        if hashlib.sha256(data).hexdigest() != file.content_hash:
            continue
        if needs_parse:
            assert parser is not None
            parsed.append((file, parser.parse(file.path, data), parser.version))
        if needs_words:
            words.append((file, file_words(data.decode("utf-8", errors="replace"))))
    return ParseWork(parsed=parsed, cleared=cleared, words=words, words_cleared=words_cleared)


class RefreshTooLarge(Exception):
    """A bounded refresh would take too long; the index was left as it was."""


class IndexService:
    def __init__(
        self,
        conn: sqlite3.Connection,
        projects: ProjectService,
        files: FileRepository,
        runs: IndexRunRepository,
        structure: StructureRepository,
        scanner: Scanner = scan_repository,
        memory_counts: Callable[[Project], dict[str, int]] | None = None,
        search_indexer: SearchIndexer | None = None,
        relationships: RelationshipService | None = None,
        relationship_counts: Callable[[Project], dict[str, int]] | None = None,
        clock: Callable[[], datetime] = utc_now,
        history_sync: Callable[[Project, str | None], object] | None = None,
    ) -> None:
        self._conn = conn
        self._projects = projects
        self._files = files
        self._runs = runs
        self._structure = structure
        self._scanner = scanner
        self._memory_counts = memory_counts
        self._search_indexer = search_indexer
        self._relationships = relationships
        self._relationship_counts = relationship_counts
        self._clock = clock
        self._history_sync = history_sync

    def _sync_history(self, project: Project, revision: str | None) -> None:
        """Read new git commits (ADR 0019). Auxiliary: never fails indexing."""
        if self._history_sync is None:
            return
        try:
            self._history_sync(project, revision)
        except Exception:
            logging.getLogger(__name__).exception("git history sync failed")

    def index_project(
        self, path: Path, options: ScanOptions | None = None, full: bool = False
    ) -> IndexRun:
        """Scan and parse the project containing ``path`` and update its stored index.

        Files whose size and modification time are unchanged are not re-read unless
        ``full`` is set. The run is recorded before scanning so a crash leaves visible
        evidence. Scanning and parsing happen outside the write lock; the snapshot, code
        structure and the run's completion are then committed atomically: readers see
        either the previous index or the new one, never a mix.
        """
        project = self._accessible(path)
        self.recover_interrupted(project)
        run = self._start(project)
        try:
            known = None if full else self._files.snapshot(project.id)
            result = self._scanner(project.root_path, options, known)
            work = self._plan(project, result)
            committed = self._commit(project, run, result, work)
        except BaseException as exc:
            self._fail(run, exc)
            raise
        self._sync_history(project, result.revision)
        return committed

    def refresh(
        self, path: Path, options: ScanOptions | None = None, max_changed: int | None = None
    ) -> IndexRun | None:
        """Bring the index up to date if the code changed and return the run. Return None
        when it did not: nothing is written then, except new timestamps for files whose
        content proved identical. What continuous indexing calls on every check.

        With ``max_changed`` (callers on a deadline, such as a briefing), a project never
        indexed, or with more files added, changed or deleted than that, is left as it
        is and :class:`RefreshTooLarge` is raised before anything is parsed or written."""
        project = self._accessible(path)
        if self._runs.latest(project.id, IndexRunStatus.SUCCEEDED) is None:
            if max_changed is not None:
                raise RefreshTooLarge("never indexed")
            return self.index_project(path, options)
        snapshot = self._files.snapshot(project.id)
        result = self._scanner(project.root_path, options, snapshot)
        if max_changed is not None:
            diff = diff_files(snapshot, result.files)
            changed = len(diff.added) + len(diff.modified) + len(diff.deleted)
            if changed > max_changed:
                raise RefreshTooLarge(f"{changed} files changed")
        work = self._plan(project, result)
        self._sync_history(project, result.revision)
        if not work.empty:
            return self._record(project, result, work)
        same_content = len(result.files) == len(snapshot) and all(
            (old := snapshot.get(f.path)) is not None
            and (old.content_hash, old.language) == (f.content_hash, f.language)
            for f in result.files
        )
        if not same_content:
            return self._record(project, result, work)
        # Only sizes or timestamps moved (typically a just-edited file whose timestamp
        # has now become trustworthy). Save them so the next check can skip the file,
        # but record no run: nothing about the code changed.
        retimed = [f for f in result.files if snapshot.get(f.path) != f]
        if retimed:
            with transaction(self._conn):
                self._files.touch(project.id, retimed)
        return None

    def _plan(self, project: Project, result: ScanResult) -> ParseWork:
        return plan_parsing(
            project.root_path,
            result.files,
            self._structure.parse_states(project.id),
            self._structure.word_hashes(project.id),
        )

    def _record(self, project: Project, result: ScanResult, work: ParseWork) -> IndexRun:
        run = self._start(project)
        try:
            return self._commit(project, run, result, work)
        except BaseException as exc:
            self._fail(run, exc)
            raise

    def _accessible(self, path: Path) -> Project:
        project = self._projects.find_project(path)
        if not project.root_path.is_dir():
            # Guard against an unmounted drive or moved repo being read as "every file
            # deleted", which would wipe the stored snapshot.
            raise InvalidPathError(
                f"Project root {project.root_path} is not accessible. "
                "Is the drive mounted or the repository moved?"
            )
        return project

    def _start(self, project: Project) -> IndexRun:
        run = IndexRun(
            id=new_id(),
            project_id=project.id,
            status=IndexRunStatus.RUNNING,
            started_at=self._clock(),
            scanner_version=SCANNER_VERSION,
            owner_pid=os.getpid(),
        )
        self._runs.save(run)
        return run

    def recover_interrupted(self, project: Project) -> list[IndexRun]:
        """Mark runs left 'running' by a process that no longer exists as failed.

        Index data is committed atomically with the run's completion, so an interrupted
        run changed nothing but its own row; marking it is the whole recovery. Runs of
        this process (other threads may be indexing) and of live processes are left.
        """
        recovered: list[IndexRun] = []
        for run in self._runs.running(project.id):
            if run.owner_pid == os.getpid() or _process_alive(run.owner_pid):
                continue
            done = dataclasses.replace(
                run,
                status=IndexRunStatus.FAILED,
                finished_at=self._clock(),
                error="interrupted: the process running it stopped before it finished; "
                "the index was left as it was before the run",
            )
            self._runs.save(done)
            recovered.append(done)
        return recovered

    def _fail(self, run: IndexRun, exc: BaseException) -> None:
        self._runs.save(
            dataclasses.replace(
                run,
                status=IndexRunStatus.FAILED,
                finished_at=self._clock(),
                error=f"{type(exc).__name__}: {exc}",
            )
        )

    def _commit(
        self, project: Project, run: IndexRun, result: ScanResult, work: ParseWork
    ) -> IndexRun:
        with transaction(self._conn):
            diff = diff_files(self._files.snapshot(project.id), result.files)
            self._files.upsert(project.id, run.id, result.files)
            self._files.delete(project.id, diff.deleted)  # cascades to structure
            for file, parsed, version in work.parsed:
                self._structure.replace(project.id, file.path, parsed, version, file.content_hash)
            for cleared_path in work.cleared:
                self._structure.clear(project.id, cleared_path)
            for file, words in work.words:
                self._structure.replace_words(project.id, file.path, file.content_hash, words)
            for cleared_path in work.words_cleared:
                self._structure.clear_words(project.id, cleared_path)
            touched = {f.path for f in (*diff.added, *diff.modified)}
            touched.update(diff.deleted, work.cleared)
            touched.update(file.path for file, _, _ in work.parsed)
            touched.update(file.path for file, _ in work.words)
            touched.update(work.words_cleared)
            if self._search_indexer is not None:
                self._search_indexer.refresh_paths(project, sorted(touched))
            if self._relationships is not None:
                # Relationships span files (an added file can resolve another's
                # import), so any change re-derives them from the stored facts.
                self._relationships.refresh(project, changed=bool(touched))
            run = dataclasses.replace(
                run,
                status=IndexRunStatus.SUCCEEDED,
                finished_at=self._clock(),
                source=result.source.value,
                changes=diff.changes(),
                parsing=work.stats(),
                skipped=result.skipped,
                revision=result.revision,
            )
            self._runs.save(run)
        return run

    def directories(self, path: Path, depth: int = 2, top: int = 40) -> list[tuple[str, int]]:
        """Indexed files per directory, ``depth`` levels deep, largest first."""
        if not 1 <= depth <= 6:
            raise InvalidInputError("depth must be between 1 and 6")
        project = self._projects.find_project(path)
        counts: Counter[str] = Counter()
        for rel in self._files.snapshot(project.id):
            parts = rel.split("/")[:-1]
            counts["/".join(parts[:depth]) or "."] += 1
        return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:top]

    def get_status(self, path: Path) -> ProjectStatus:
        """Describe the project containing ``path`` and the state of its index."""
        project = self._projects.find_project(path)
        self.recover_interrupted(project)
        last_success = self._runs.latest(project.id, IndexRunStatus.SUCCEEDED)
        roles: Counter[str] = Counter(
            file_role(f.path, f.language).value for f in self._files.snapshot(project.id).values()
        )
        symbol_count, import_count = self._structure.counts(project.id)
        return ProjectStatus(
            project=project,
            index_state=IndexState.INDEXED if last_success else IndexState.NEVER_INDEXED,
            last_run=self._runs.latest(project.id),
            last_successful_run=last_success,
            file_count=self._files.count(project.id),
            languages=self._files.language_counts(project.id),
            symbol_count=symbol_count,
            import_count=import_count,
            parse_issues=self._structure.issue_counts(project.id),
            memories=self._memory_counts(project) if self._memory_counts else {},
            relationships=(self._relationship_counts(project) if self._relationship_counts else {}),
            roles=dict(roles.most_common()),
        )


def _process_alive(pid: int | None) -> bool:
    """Whether a local process with this id exists. Unknown owner (runs recorded
    before owners were) counts as gone."""
    if pid is None or pid <= 0:
        return False
    if os.name == "nt":
        # os.kill(pid, 0) sends CTRL_C_EVENT on Windows; never risk it. Unrecovered runs
        # only stay labelled 'running', they do not affect the index.
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # exists, owned by another user
    except OSError:
        return False
    return True
