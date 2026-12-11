"""Build and maintain search documents from code structure and memories.

Kept in sync incrementally: index runs refresh the documents of files that changed,
and memory changes refresh that memory's document. A project whose documents were
built by an older builder (``SEARCH_VERSION``) is rebuilt in full on next use.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from pathlib import PurePosixPath

from bitroot.domain.memory import Memory, MemoryStatus
from bitroot.domain.models import CodeSymbol, Project
from bitroot.domain.search import ResultKind, cjk_pairs, index_terms
from bitroot.storage.memory import MemoryFilter, MemoryRepository
from bitroot.storage.search import SearchDocument, SearchRepository
from bitroot.storage.structure import ParseState, StructureRepository

# Bump when document contents change, so existing projects are rebuilt.
SEARCH_VERSION = 3  # 3: words in any script, CJK character pairs (QA-6)


def symbol_ref(path: str, symbol: CodeSymbol) -> str:
    return f"{path}::{symbol.qualified_name}@{symbol.start_line}"


def parse_symbol_ref(ref: str) -> tuple[str, str, int]:
    path, _, rest = ref.partition("::")
    qualified_name, _, line = rest.rpartition("@")
    return path, qualified_name, int(line)


def _file_document(
    path: str, state: ParseState, modules: Sequence[str], words: str
) -> SearchDocument:
    pure = PurePosixPath(path)
    return SearchDocument(
        kind=ResultKind.FILE,
        ref=path,
        path=path,
        name=index_terms(pure.stem),
        context=index_terms(str(pure.parent), state.language),
        body=index_terms(*modules),
        words=words,
    )


def _symbol_document(path: str, symbol: CodeSymbol) -> SearchDocument:
    return SearchDocument(
        kind=ResultKind.SYMBOL,
        ref=symbol_ref(path, symbol),
        path=path,
        name=index_terms(symbol.name),
        context=index_terms(path, symbol.parent, symbol.kind.value),
        body=" ".join(filter(None, [index_terms(symbol.signature), symbol.doc])),
    )


def _memory_document(memory: Memory) -> SearchDocument:
    return SearchDocument(
        kind=ResultKind.MEMORY,
        ref=memory.id,
        path=None,
        name=memory.title,
        context=index_terms(memory.kind.value, *memory.tags, *(a.label for a in memory.anchors)),
        # CJK titles and bodies are one token per run: add their character pairs.
        body=" ".join([memory.body, *cjk_pairs(f"{memory.title} {memory.body}")]),
    )


class SearchIndexer:
    def __init__(
        self,
        search: SearchRepository,
        structure: StructureRepository,
        memories: MemoryRepository,
    ) -> None:
        self._search = search
        self._structure = structure
        self._memories = memories

    def is_current(self, project: Project) -> bool:
        return self._search.version(project.id) == SEARCH_VERSION

    def rebuild(self, project: Project) -> None:
        """Recreate every search document of a project. Call inside a transaction."""
        self._search.delete_project(project.id)
        states = self._structure.parse_states(project.id)
        self._search.add(project.id, self._code_documents(project, states, None))
        active = self._memories.query(project.id, MemoryFilter(statuses=[MemoryStatus.ACTIVE]))
        self._search.add(project.id, (_memory_document(m) for m in active))
        self._search.set_version(project.id, SEARCH_VERSION)

    def refresh_paths(self, project: Project, paths: Sequence[str]) -> None:
        """Re-derive documents for files that were added, changed, re-parsed or deleted."""
        if not self.is_current(project):
            self.rebuild(project)
            return
        if not paths:
            return
        self._search.delete_paths(project.id, paths)
        states = {
            p: s for p in paths if (s := self._structure.parse_state(project.id, p)) is not None
        }
        self._search.add(project.id, self._code_documents(project, states, list(states)))

    def refresh_memory(self, project: Project, memory: Memory) -> None:
        if not self.is_current(project):
            return  # the next rebuild will include it
        self._search.delete_memory(project.id, memory.id)
        if memory.status is MemoryStatus.ACTIVE:
            self._search.add(project.id, [_memory_document(memory)])

    def _code_documents(
        self, project: Project, states: dict[str, ParseState], paths: list[str] | None
    ) -> Iterable[SearchDocument]:
        symbols = self._structure.symbols_by_path(project.id, paths)
        modules = self._structure.import_modules_by_path(project.id, paths)
        words = self._structure.words_by_path(project.id, paths)
        for path in sorted(states):
            yield _file_document(path, states[path], modules.get(path, []), words.get(path, ""))
            for symbol in symbols.get(path, []):
                yield _symbol_document(path, symbol)
