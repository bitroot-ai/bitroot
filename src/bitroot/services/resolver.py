"""Turn stored imports, references and symbols into relationships. Pure: no I/O.

Module resolution
-----------------
Python
  * relative (``from .x import y``): exact, from the importing file's package.
  * absolute (``import a.b``): matched against every file's dotted module path. A file
    ``root/a/b.py`` provides ``a.b`` only if ``root`` is not itself a package (it has
    no ``__init__.py``) — the same rule the interpreter applies to ``sys.path``
    entries. Standard-library names are external. One match is resolved; several
    matches pick the nearest to the importer and are labelled inferred.
TypeScript / JavaScript
  * relative (``./x``): TypeScript's rules — extensions, ``index`` files, and ``.js``
    specifiers that name ``.ts`` sources.
  * ``compilerOptions.paths`` / ``baseUrl`` from the nearest ``tsconfig.json`` or
    ``jsconfig.json`` (following ``extends``).
  * workspace packages (a ``package.json`` in the project declares the name): its
    ``source``/``types``/``main``/``exports`` entry when that is an indexed source
    file (resolved); otherwise ``src/index`` or the ``dist/``→``src/`` counterpart
    by convention (inferred).
  * anything else is external.

Reference resolution (calls, bases, JSX renders)
------------------------------------------------
Resolved: same-file definitions, nested scopes, import bindings (following
re-exports and ``*`` re-exports through barrel files), ``module.member`` through
module imports, ``self.m()``/``this.m()`` within a class including inherited methods,
``self.repo.m()`` through the attribute's declared or constructed type, and
``Cls().m()``.
Inferred: when the code gives no binding (e.g. a method on a local variable), the
name is linked only if exactly one project symbol has it and it is not a common
built-in name. Calls to external code are not stored.
"""

from __future__ import annotations

import builtins
import json
import posixpath
import re
import sys
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

from bitroot.domain.models import CodeReference, CodeSymbol, ImportRef, ReferenceKind, SymbolKind
from bitroot.domain.relationships import RelationKind, Relationship, Resolution, is_test_path

# Bump when resolution rules change, so stored relationships are rebuilt.
RESOLVER_VERSION = 2  # 2: Go packages (ADR 0022)

_TS_LANGUAGES = frozenset({"typescript", "javascript"})
_TS_EXTENSIONS = (".ts", ".tsx", ".d.ts", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts")
_JS_TO_TS = {".js": (".ts", ".tsx"), ".jsx": (".tsx",), ".mjs": (".mts",), ".cjs": (".cts",)}
_GO_MODULE = re.compile(r"^\s*module\s+\"?([^\s\"]+)\"?", re.M)
_MAX_HOPS = 8  # re-export / inheritance chains followed before giving up

_REFERENCE_KINDS = {
    ReferenceKind.CALL: RelationKind.CALLS,
    ReferenceKind.INHERIT: RelationKind.INHERITS,
    ReferenceKind.RENDER: RelationKind.RENDERS,
}

# Names never linked by the unique-name heuristic: built-ins and ubiquitous methods
# whose project definition is far less likely than a built-in or library call.
COMMON_NAMES = frozenset(
    {
        # Python built-ins and dunder-ish helpers
        *dir(builtins),
        # JavaScript globals
        "fetch", "setTimeout", "setInterval", "clearTimeout", "clearInterval", "parseInt",
        "parseFloat", "require", "Promise", "Error", "Date", "Array", "Object", "String",
        "Number", "Boolean", "Map", "Set", "JSON", "Math", "console", "Symbol", "RegExp",
        # very common methods (collections, strings, promises, DOM, ORMs)
        "get", "set", "has", "add", "delete", "remove", "update", "save", "create", "run",
        "map", "filter", "reduce", "find", "forEach", "some", "every", "push", "pop",
        "shift", "slice", "splice", "join", "split", "replace", "trim", "includes",
        "indexOf", "keys", "values", "items", "entries", "append", "extend", "insert",
        "copy", "clear", "sort", "reverse", "format", "strip", "lower", "upper", "then",
        "catch", "finally", "toString", "valueOf", "apply", "call", "bind", "emit",
        "close", "open", "read", "write", "send", "start", "stop", "init", "load",
        "parse", "render", "validate", "execute", "process", "handle", "dispatch",
        "subscribe", "next", "all", "first", "last", "count", "exists", "filter_by",
        "order_by", "select", "where", "list", "post", "put", "patch", "fetch_one",
        "log", "info", "debug", "warn", "warning", "error", "exception", "assert",
    }
)  # fmt: skip


# -- configuration (tsconfig / package.json) ------------------------------------------


@dataclass(frozen=True, slots=True)
class PathAlias:
    pattern: str  # e.g. "@/*"
    targets: tuple[str, ...]  # project-relative, may contain one "*"


@dataclass(frozen=True, slots=True)
class TsConfig:
    directory: str  # project-relative directory the config governs ("" = root)
    base_url: str | None  # project-relative
    paths: tuple[PathAlias, ...] = ()


@dataclass(frozen=True, slots=True)
class WorkspacePackage:
    name: str
    directory: str  # project-relative
    entries: tuple[str, ...] = ()  # declared entry points, project-relative


@dataclass(frozen=True, slots=True)
class GoModule:
    directory: str  # project-relative directory holding go.mod ("" = root)
    path: str  # module path declared in go.mod, e.g. "github.com/acme/shop"


@dataclass(frozen=True, slots=True)
class ProjectConfig:
    tsconfigs: tuple[TsConfig, ...] = ()
    packages: tuple[WorkspacePackage, ...] = ()
    problems: tuple[str, ...] = ()  # config files that could not be read or parsed
    go_modules: tuple[GoModule, ...] = ()


def load_project_config(
    config_paths: Iterable[str], read: Callable[[str], bytes | None]
) -> ProjectConfig:
    """Read ``package.json``, ``tsconfig.json``/``jsconfig.json`` and ``go.mod`` files."""
    problems: list[str] = []
    packages: list[WorkspacePackage] = []
    scope_configs: list[str] = []
    go_modules: list[GoModule] = []
    for path in sorted(config_paths):
        name = PurePosixPath(path).name
        if name == "go.mod":
            raw = read(path)
            match = _GO_MODULE.search(raw.decode("utf-8", "replace")) if raw else None
            if match:
                go_modules.append(GoModule(_dirname(path), match.group(1)))
            else:
                problems.append(f"{path}: no module line")
        elif name == "package.json":
            data = _read_json(path, read, problems)
            if isinstance(data, dict) and isinstance(data.get("name"), str):
                packages.append(_package(path, data))
        elif name in ("tsconfig.json", "jsconfig.json"):
            scope_configs.append(path)

    tsconfigs: list[TsConfig] = []
    for path in scope_configs:
        options = _effective_compiler_options(path, read, packages, problems)
        if options is not None:
            tsconfigs.append(options)
    return ProjectConfig(tuple(tsconfigs), tuple(packages), tuple(problems), tuple(go_modules))


def _package(path: str, data: dict[str, Any]) -> WorkspacePackage:
    directory = _dirname(path)
    entries: list[str] = []
    for key in ("source", "types", "typings", "module", "main"):
        value = data.get(key)
        if isinstance(value, str):
            entries.append(value)
    exports = data.get("exports")
    root_export = exports.get(".") if isinstance(exports, dict) else exports
    if isinstance(root_export, dict):
        root_export = next(
            (root_export[k] for k in ("source", "types", "import", "default", "require")
             if isinstance(root_export.get(k), str)),
            None,
        )  # fmt: skip
    if isinstance(root_export, str):
        entries.append(root_export)
    resolved = [p for e in entries if (p := _join(directory, e)) is not None]
    return WorkspacePackage(data["name"], directory, tuple(dict.fromkeys(resolved)))


def _effective_compiler_options(
    path: str,
    read: Callable[[str], bytes | None],
    packages: Sequence[WorkspacePackage],
    problems: list[str],
) -> TsConfig | None:
    """Merge ``baseUrl``/``paths`` along the ``extends`` chain (child wins)."""
    base_url: str | None = None
    paths: tuple[PathAlias, ...] | None = None
    current: str | None = path
    seen: set[str] = set()
    while current is not None and current not in seen and len(seen) < _MAX_HOPS:
        seen.add(current)
        data = _read_json(current, read, problems)
        if not isinstance(data, dict):
            break
        directory = _dirname(current)
        options = data.get("compilerOptions")
        options = options if isinstance(options, dict) else {}
        if base_url is None and isinstance(options.get("baseUrl"), str):
            base_url = _join(directory, options["baseUrl"])
        if paths is None and isinstance(options.get("paths"), dict):
            # Targets are relative to baseUrl when set, else to this config's directory.
            anchor = base_url if base_url is not None else directory
            paths = tuple(
                PathAlias(pattern, tuple(t for v in targets if (t := _join(anchor, v))))
                for pattern, targets in options["paths"].items()
                if isinstance(targets, list) and all(isinstance(v, str) for v in targets)
            )
        extends = data.get("extends")
        current = (
            _extends_target(directory, extends, packages) if isinstance(extends, str) else None
        )
    # Returned even without paths: the nearest config governs its directory, so a
    # parent directory's aliases must not leak into it.
    return TsConfig(_dirname(path), base_url, paths or ())


def _extends_target(
    directory: str, extends: str, packages: Sequence[WorkspacePackage]
) -> str | None:
    if extends.startswith("."):
        target = _join(directory, extends)
    else:
        package = _match_package(extends, packages)
        if package is None:
            return None  # a config from node_modules: not part of the project
        pkg, sub = package
        target = _join(pkg.directory, sub or "tsconfig.json")
    if target is not None and not target.endswith(".json"):
        target += ".json"
    return target


def _read_json(path: str, read: Callable[[str], bytes | None], problems: list[str]) -> Any:
    data = read(path)
    if data is None:
        return None
    try:
        return json.loads(_strip_jsonc(data.decode("utf-8", errors="replace")))
    except ValueError:
        problems.append(f"{path}: not valid JSON")
        return None


def _strip_jsonc(text: str) -> str:
    """Remove // and /* */ comments, then trailing commas, leaving strings intact."""
    return _scan_json(_scan_json(text, comments=True), comments=False)


def _scan_json(text: str, comments: bool) -> str:
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            out.append(text[i : j + 1])
            i = j + 1
        elif comments and text.startswith("//", i):
            while i < n and text[i] != "\n":
                i += 1
        elif comments and text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end < 0 else end + 2
        elif not comments and ch == ",":
            j = i + 1
            while j < n and text[j] in " \t\r\n":
                j += 1
            if j >= n or text[j] not in "}]":
                out.append(ch)  # not a trailing comma
            i += 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


# -- facts in, relationships out --------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FileFacts:
    path: str
    language: str | None
    symbols: Sequence[CodeSymbol] = ()
    imports: Sequence[ImportRef] = ()
    references: Sequence[CodeReference] = ()


@dataclass(frozen=True, slots=True)
class _Module:
    """Where an import specifier leads."""

    path: str | None
    resolution: Resolution
    method: str


@dataclass(frozen=True, slots=True)
class _Binding:
    """What a local name refers to: a module, or a named export of a module."""

    module: _Module
    name: str | None  # None = the module itself


Target = tuple[str, str | None]  # (path, qualified symbol name or None for the module)


@dataclass
class _Found:
    target: Target
    resolution: Resolution
    method: str


@dataclass
class _Index:
    files: dict[str, FileFacts]
    all_paths: frozenset[str]
    symbols: dict[str, dict[str, CodeSymbol]] = field(default_factory=dict)
    by_name: dict[str, list[tuple[str, CodeSymbol]]] = field(default_factory=dict)
    bindings: dict[str, dict[str, _Binding]] = field(default_factory=dict)
    module_prefixes: dict[str, dict[str, _Module]] = field(default_factory=dict)
    stars: dict[str, list[_Module]] = field(default_factory=dict)


def resolve_project(
    files: Mapping[str, FileFacts],
    config: ProjectConfig,
    all_paths: Iterable[str] | None = None,
) -> list[Relationship]:
    """Every relationship derivable from the facts, strongest duplicate kept."""
    resolver = _Resolver(files, config, all_paths)
    return resolver.run()


class _Resolver:
    def __init__(
        self,
        files: Mapping[str, FileFacts],
        config: ProjectConfig,
        all_paths: Iterable[str] | None,
    ) -> None:
        self.config = config
        paths = frozenset(all_paths) if all_paths is not None else frozenset(files)
        self.index = _Index(dict(files), paths | frozenset(files))
        self.packages = sorted(config.packages, key=lambda p: -len(p.name))
        self.tsconfig_by_dir = {c.directory: c for c in config.tsconfigs}
        self._py_modules: dict[str, list[tuple[str, str]]] = defaultdict(list)
        self._py_package_dirs: set[str] = set()
        self._py_roots: set[str] = set()
        self._module_memo: dict[tuple[str, str], _Module] = {}
        self._export_memo: dict[tuple[str, str], _Found | None] = {}
        self._inherit_memo: dict[tuple[str, str], list[Target]] = {}
        self._attributes: dict[tuple[str, str], str] = {}  # (path, "Class.attr") -> type
        self._build_python_modules()
        self._build_symbols()
        self._build_bindings()
        self._build_go()

    # -- indexes ------------------------------------------------------------------

    def _build_python_modules(self) -> None:
        python = [f.path for f in self.index.files.values() if f.language == "python"]
        for path in python:
            if PurePosixPath(path).name == "__init__.py":
                self._py_package_dirs.add(_dirname(path))
        for path in python:
            pure = PurePosixPath(path)
            parts = list(pure.parent.parts)
            if pure.stem != "__init__":
                parts.append(pure.stem)
            for k in range(1, len(parts) + 1):
                root = "/".join(parts[:-k])
                self._py_modules[".".join(parts[-k:])].append((path, root))
                if root not in self._py_package_dirs:
                    self._py_roots.add(parts[-k])  # importable top-level name

    def _build_symbols(self) -> None:
        for facts in self.index.files.values():
            table: dict[str, CodeSymbol] = {}
            for ref in facts.references:
                if ref.kind is ReferenceKind.ATTRIBUTE and ref.source:
                    self._attributes.setdefault((facts.path, ref.source), ref.target)
            for symbol in facts.symbols:
                table.setdefault(symbol.qualified_name, symbol)
                self.index.by_name.setdefault(symbol.name, []).append((facts.path, symbol))
            self.index.symbols[facts.path] = table

    def _build_bindings(self) -> None:
        for facts in self.index.files.values():
            bindings: dict[str, _Binding] = {}
            prefixes: dict[str, _Module] = {}
            stars: list[_Module] = []
            python = facts.language == "python"
            for ref in facts.imports:
                if python:
                    self._python_binding(facts.path, ref, bindings, prefixes, stars)
                else:
                    module = self.resolve_module(facts.path, facts.language, ref.module)
                    if ref.name == "*" and ref.alias is None:
                        stars.append(module)  # export * from "m"
                    elif ref.name == "*" or ref.name is None:
                        if ref.alias:
                            bindings[ref.alias] = _Binding(module, None)
                    else:
                        bindings[ref.alias or ref.name] = _Binding(module, ref.name)
            self.index.bindings[facts.path] = bindings
            self.index.module_prefixes[facts.path] = prefixes
            self.index.stars[facts.path] = stars

    def _python_binding(
        self,
        path: str,
        ref: ImportRef,
        bindings: dict[str, _Binding],
        prefixes: dict[str, _Module],
        stars: list[_Module],
    ) -> None:
        if ref.name is None:  # import a.b.c [as x]
            module = self.resolve_module(path, "python", ref.module)
            if ref.alias:
                bindings[ref.alias] = _Binding(module, None)
            else:
                prefixes[ref.module] = module
                head = ref.module.split(".")[0]
                if head != ref.module:
                    bindings.setdefault(
                        head, _Binding(self.resolve_module(path, "python", head), None)
                    )
                else:
                    bindings[head] = _Binding(module, None)
            return
        if ref.name == "*":
            stars.append(self.resolve_module(path, "python", ref.module))
            return
        submodule = self.resolve_module(path, "python", _python_join(ref.module, ref.name))
        if submodule.path is not None:
            bindings[ref.alias or ref.name] = _Binding(submodule, None)
        else:
            module = self.resolve_module(path, "python", ref.module)
            bindings[ref.alias or ref.name] = _Binding(module, ref.name)

    # -- Go (ADR 0022) ----------------------------------------------------------------
    # A Go package is a directory; every file in it shares one namespace.

    def _build_go(self) -> None:
        self._go_files: dict[str, list[str]] = defaultdict(list)
        self._go_top: dict[str, dict[str, tuple[str, CodeSymbol]]] = defaultdict(dict)
        self._go_methods: dict[str, dict[str, tuple[str, CodeSymbol]]] = defaultdict(dict)
        self._go_bindings: dict[str, dict[str, _Module]] = {}
        self._go_dots: dict[str, list[str]] = {}
        go = sorted(
            (f for f in self.index.files.values() if f.language == "go"),
            key=lambda f: (is_test_path(f.path), f.path),  # non-test definitions win
        )
        for facts in go:
            directory = _dirname(facts.path)
            self._go_files[directory].append(facts.path)
            for symbol in facts.symbols:
                table = self._go_methods if symbol.kind is SymbolKind.METHOD else self._go_top
                if symbol.kind is SymbolKind.METHOD or symbol.parent is None:
                    table[directory].setdefault(symbol.qualified_name, (facts.path, symbol))
        self._go_mods = sorted(self.config.go_modules, key=lambda m: -len(m.path))
        for facts in go:
            bindings: dict[str, _Module] = {}
            dots: list[str] = []
            for ref in facts.imports:
                module = self._go_package(ref.module)
                if ref.alias == "." and module.path is not None:
                    dots.append(module.path)
                elif ref.alias != "_":
                    bindings[ref.alias or _go_package_name(ref.module)] = module
            self._go_bindings[facts.path] = bindings
            self._go_dots[facts.path] = dots

    def _go_package(self, spec: str) -> _Module:
        """Import path → package directory (``path`` is a directory here, not a file)."""
        for mod in self._go_mods:
            if spec == mod.path or spec.startswith(mod.path + "/"):
                rest = spec[len(mod.path) :].strip("/")
                directory = (
                    posixpath.join(mod.directory, rest).strip("/") if rest else mod.directory
                )
                if directory in self._go_files:
                    return _Module(directory, Resolution.RESOLVED, "go_module")
                return _Module(None, Resolution.UNRESOLVED, "go_module")
        return _Module(None, Resolution.EXTERNAL, "go_module")

    def _go_reference(self, path: str, ref: CodeReference) -> _Found | None:
        directory = _dirname(path)
        parts = ref.target.split(".")
        top = self._go_top.get(directory, {})
        methods = self._go_methods.get(directory, {})
        if parts[0] == "self":
            receiver = (ref.source or "").split(".")[0]
            hit = methods.get(f"{receiver}.{parts[1]}") if len(parts) == 2 else None
            if hit is not None:
                return _Found((hit[0], hit[1].qualified_name), Resolution.RESOLVED, "receiver")
            return self._infer(path, parts)  # field of the receiver, embedded type…
        if len(parts) == 1:
            hit = top.get(parts[0])
            if hit is not None:
                return _Found((hit[0], hit[1].qualified_name), Resolution.RESOLVED, "same_package")
            for dot in self._go_dots.get(path, []):
                hit = self._go_top[dot].get(parts[0])
                if hit is not None:
                    return _Found(
                        (hit[0], hit[1].qualified_name), Resolution.RESOLVED, "dot_import"
                    )
            return None  # builtin (len, make…) or a function value: not followed
        module = self._go_bindings.get(path, {}).get(parts[0])
        if module is not None:
            if module.path is None or len(parts) != 2:
                return None  # outside the project, or pkg.Var.M(): not statically known
            hit = self._go_top[module.path].get(parts[1])
            if hit is None:
                return None
            return _Found((hit[0], hit[1].qualified_name), module.resolution, "import_binding")
        if len(parts) == 2 and parts[0] in top:  # T.Method expression
            hit = methods.get(".".join(parts))
            if hit is not None:
                return _Found((hit[0], hit[1].qualified_name), Resolution.RESOLVED, "same_package")
        return self._infer(path, parts)

    def _go_import_relationships(
        self, facts: FileFacts, used: dict[str, set[str]]
    ) -> Iterable[Relationship]:
        """One IMPORTS link per file of the imported package that this file uses; a
        package imported only for side effects links to its first file."""
        for ref in facts.imports:
            module = self._go_package(ref.module)
            if module.path is None:
                yield Relationship(
                    RelationKind.IMPORTS, facts.path, None, None, None, ref.module,
                    module.resolution, module.method, ref.line,
                )  # fmt: skip
                continue
            files = [f for f in self._go_files[module.path] if not is_test_path(f)]
            targets = sorted(used.get(module.path, set())) or files[:1]
            for target in targets:
                yield Relationship(
                    RelationKind.IMPORTS, facts.path, None, target, None, ref.module,
                    module.resolution, "go_package", ref.line,
                )  # fmt: skip

    # -- module resolution --------------------------------------------------------

    def resolve_module(self, importer: str, language: str | None, spec: str) -> _Module:
        key = (importer, spec)
        if key not in self._module_memo:
            if language == "python":
                result = self._python_module(importer, spec)
            else:
                result = self._ts_module(importer, spec)
            self._module_memo[key] = result
        return self._module_memo[key]

    def _python_module(self, importer: str, spec: str) -> _Module:
        if spec.startswith("."):
            level = len(spec) - len(spec.lstrip("."))
            base = _dirname(importer)
            for _ in range(level - 1):
                base = _dirname(base)
            rest = spec[level:]
            target = "/".join(filter(None, [base, *rest.split(".")])) if rest else base
            for candidate in (f"{target}.py", _join_path(target, "__init__.py")):
                if candidate in self.index.files:
                    return _Module(candidate, Resolution.RESOLVED, "relative_module")
            return _Module(None, Resolution.UNRESOLVED, "relative_module")

        top = spec.split(".")[0]
        if top in sys.stdlib_module_names or top == "__future__":
            return _Module(None, Resolution.EXTERNAL, "standard_library")
        candidates = [
            path
            for path, root in self._py_modules.get(spec, [])
            if root not in self._py_package_dirs
        ]
        if not candidates:
            if top in self._py_roots:
                return _Module(None, Resolution.UNRESOLVED, "module_path")
            return _Module(None, Resolution.EXTERNAL, "third_party")
        if len(candidates) == 1:
            only = candidates[0]
            sure = "." in spec or _dirname(only) == _dirname(importer)
            return _Module(
                only,
                Resolution.RESOLVED if sure else Resolution.INFERRED,
                "module_path" if sure else "top_level_module_name",
            )
        nearest = max(candidates, key=lambda c: (_common_prefix(c, importer), -len(c), c))
        return _Module(nearest, Resolution.INFERRED, "module_path_nearest")

    def _ts_module(self, importer: str, spec: str) -> _Module:
        spec = spec.split("?", 1)[0].split("#", 1)[0]  # bundler queries: "./logo.svg?url"
        if spec.startswith("."):
            base = _join(_dirname(importer), spec)
            found = self._ts_file(base) if base is not None else None
            if found:
                return _Module(found, Resolution.RESOLVED, "relative_path")
            return _Module(None, Resolution.UNRESOLVED, "relative_path")

        config = self._tsconfig_for(importer)
        if config is not None:
            alias_matched = False
            for alias in sorted(config.paths, key=lambda a: -len(a.pattern.split("*")[0])):
                star = _match_pattern(alias.pattern, spec)
                if star is None:
                    continue
                alias_matched = True
                for target in alias.targets:
                    found = self._ts_file(target.replace("*", star, 1))
                    if found:
                        return _Module(found, Resolution.RESOLVED, "tsconfig_paths")
            if config.base_url is not None:
                found = self._ts_file(_join_path(config.base_url, spec))
                if found:
                    return _Module(found, Resolution.RESOLVED, "tsconfig_base_url")
            if alias_matched:
                return _Module(None, Resolution.UNRESOLVED, "tsconfig_paths")

        package = _match_package(spec, self.packages)
        if package is not None:
            return self._workspace_module(*package)
        return _Module(None, Resolution.EXTERNAL, "third_party")

    def _workspace_module(self, package: WorkspacePackage, sub: str) -> _Module:
        if not sub:
            for entry in package.entries:
                if entry in self.index.files:
                    return _Module(entry, Resolution.RESOLVED, "workspace_package")
            conventions = [
                *(_dist_to_src(e) for e in package.entries),
                _join_path(package.directory, "src/index"),
                _join_path(package.directory, "index"),
            ]
        else:
            conventions = [
                _join_path(package.directory, f"src/{sub}"),
                _join_path(package.directory, sub),
            ]
        for candidate in conventions:
            if candidate is not None and (found := self._ts_file(candidate)):
                return _Module(found, Resolution.INFERRED, "workspace_package_convention")
        return _Module(None, Resolution.UNRESOLVED, "workspace_package")

    def _ts_file(self, base: str) -> str | None:
        files = self.index.all_paths
        if base in files and PurePosixPath(base).suffix:
            return base
        suffix = PurePosixPath(base).suffix
        if suffix in _JS_TO_TS:
            stem = base[: -len(suffix)]
            for ext in _JS_TO_TS[suffix]:
                if stem + ext in files:
                    return stem + ext
        for ext in _TS_EXTENSIONS:
            if base + ext in files:
                return base + ext
        for ext in _TS_EXTENSIONS:
            candidate = _join_path(base, "index" + ext)
            if candidate in files:
                return candidate
        return None

    def _tsconfig_for(self, path: str) -> TsConfig | None:
        directory = _dirname(path)
        while True:
            if directory in self.tsconfig_by_dir:
                return self.tsconfig_by_dir[directory]
            if not directory:
                return None
            directory = _dirname(directory)

    # -- names --------------------------------------------------------------------

    def find_export(self, path: str, name: str, hops: int = 0) -> _Found | None:
        """Where ``name``, as exported by module ``path``, is defined."""
        key = (path, name)
        if key in self._export_memo:
            return self._export_memo[key]
        self._export_memo[key] = None  # cycle guard
        result = self._find_export(path, name, hops)
        self._export_memo[key] = result
        return result

    def _find_export(self, path: str, name: str, hops: int) -> _Found | None:
        if hops > _MAX_HOPS:
            return None
        symbols = self.index.symbols.get(path, {})
        if name == "default":
            for symbol in symbols.values():
                if symbol.parent is None and symbol.signature.startswith("export default"):
                    return _Found(
                        (path, symbol.qualified_name), Resolution.RESOLVED, "default_export"
                    )
        elif name in symbols and symbols[name].parent is None:
            return _Found((path, name), Resolution.RESOLVED, "definition")
        binding = self.index.bindings.get(path, {}).get(name)
        if binding is not None:
            return self._follow(binding, hops + 1)
        for module in self.index.stars.get(path, []):
            if module.path is not None:
                found = self.find_export(module.path, name, hops + 1)
                if found is not None:
                    return _weaker(found, module.resolution, found.method)
        return None

    def _follow(self, binding: _Binding, hops: int) -> _Found | None:
        module = binding.module
        if module.path is None:
            return None
        if binding.name is None:
            return _Found((module.path, None), module.resolution, module.method)
        found = self.find_export(module.path, binding.name, hops)
        if found is None:
            return None
        return _weaker(found, module.resolution, found.method)

    # -- references ---------------------------------------------------------------

    def resolve_reference(self, path: str, ref: CodeReference) -> _Found | None:
        # "Service().run": the instance's members are looked up on the class.
        parts = [p.removesuffix("()") for p in ref.target.split(".")]
        head = parts[0]
        if head in ("self", "this", "cls"):
            cls = self._enclosing_class(path, ref.source)
            if cls is None or len(parts) < 2:
                return None
            if len(parts) > 2:  # self.repo.save()
                return self._through_attribute(path, cls, parts) or self._infer(path, parts)
            own = self._method(path, cls, parts[1], 0)
            if own is None:
                return None
            method = "self_method" if own == (path, f"{cls}.{parts[1]}") else "inherited_method"
            return _Found(own, Resolution.RESOLVED, method)
        if head == "super":
            return None

        base = self._resolve_head(path, ref.source, parts)
        if base is None:
            return self._infer(path, parts)
        found, consumed = base
        if found is None:
            return None  # bound to something outside the project
        target: Target = found.target
        for part in parts[consumed:]:
            next_target = self._member(target, part)
            if next_target is None:
                return None  # e.g. an attribute of an instance: not statically known
            target = next_target
        return _Found(target, found.resolution, found.method)

    def _through_attribute(self, path: str, cls: str, parts: list[str]) -> _Found | None:
        declared = self._attribute_type(path, cls, parts[1], 0)
        if declared is None:
            return None
        owner_path, owner, type_name = declared
        if type_name.split(".", 1)[0] in ("self", "this", "cls"):
            return None  # `self.data = self.data.copy()`: no static type, and it would loop
        found = self.resolve_reference(
            owner_path, CodeReference(ReferenceKind.CALL, owner, type_name, 0)
        )
        if found is None or found.target[1] is None:
            return None
        type_symbol = self.index.symbols.get(found.target[0], {}).get(found.target[1])
        if type_symbol is None or type_symbol.kind not in (SymbolKind.CLASS, SymbolKind.INTERFACE):
            return None  # e.g. assigned from a factory function: type unknown
        target: Target = found.target
        for part in parts[2:]:
            next_target = self._member(target, part)
            if next_target is None:
                return None
            target = next_target
        return _Found(target, found.resolution, "attribute_type")

    def _attribute_type(
        self, path: str, cls: str, attribute: str, depth: int
    ) -> tuple[str, str, str] | None:
        """(file, class, type name) declaring ``cls.attribute``, searching base classes."""
        if depth > _MAX_HOPS:
            return None
        declared = self._attributes.get((path, f"{cls}.{attribute}"))
        if declared is not None:
            return path, cls, declared
        for base_path, base in self._bases(path, cls):
            if base is not None:
                found = self._attribute_type(base_path, base, attribute, depth + 1)
                if found is not None:
                    return found
        return None

    def _resolve_head(
        self, path: str, source: str | None, parts: list[str]
    ) -> tuple[_Found | None, int] | None:
        """Resolve the leading name. None = no binding at all (may be inferred);
        (None, n) = bound to something external."""
        head = parts[0]
        symbols = self.index.symbols.get(path, {})
        scope = source
        while scope:
            enclosing = symbols.get(scope)
            if enclosing is not None and enclosing.kind is not SymbolKind.CLASS:
                local = f"{scope}.{head}"
                if local in symbols:
                    return _Found((path, local), Resolution.RESOLVED, "local_scope"), 1
            scope = enclosing.parent if enclosing is not None else None
        if head in symbols and symbols[head].parent is None:
            return _Found((path, head), Resolution.RESOLVED, "same_file"), 1

        prefixes = self.index.module_prefixes.get(path, {})
        for k in range(len(parts) - 1, 0, -1):
            module = prefixes.get(".".join(parts[:k]))
            if module is not None:
                if module.path is None:
                    return None if module.resolution is Resolution.UNRESOLVED else (None, k)
                return _Found((module.path, None), module.resolution, "import_binding"), k

        binding = self.index.bindings.get(path, {}).get(head)
        if binding is None:
            for module in self.index.stars.get(path, []):  # from m import *
                if module.path is not None and (found := self.find_export(module.path, head)):
                    return _weaker(found, module.resolution, "star_import"), 1
            return None
        if binding.module.path is None:
            if binding.module.resolution is Resolution.UNRESOLVED:
                return None  # project-local but unresolved: let inference try
            return None, 1
        found = self._follow(binding, 0)
        if found is None:
            return None
        return _Found(found.target, found.resolution, "import_binding"), 1

    def _member(self, target: Target, name: str) -> Target | None:
        path, symbol = target
        if symbol is None:
            found = self.find_export(path, name)
            return found.target if found is not None else None
        nested = f"{symbol}.{name}"
        if nested in self.index.symbols.get(path, {}):
            return (path, nested)
        return self._method(path, symbol, name, 0)

    def _method(self, path: str, cls: str, name: str, depth: int) -> Target | None:
        if depth > _MAX_HOPS:
            return None
        if f"{cls}.{name}" in self.index.symbols.get(path, {}):
            return (path, f"{cls}.{name}")
        for base_path, base in self._bases(path, cls):
            if base is not None:
                found = self._method(base_path, base, name, depth + 1)
                if found is not None:
                    return found
        return None

    def _bases(self, path: str, cls: str) -> list[Target]:
        key = (path, cls)
        if key not in self._inherit_memo:
            self._inherit_memo[key] = []
            bases: list[Target] = []
            for ref in self.index.files[path].references if path in self.index.files else ():
                if ref.kind is ReferenceKind.INHERIT and ref.source == cls:
                    found = self.resolve_reference(path, ref)
                    if found is not None and found.resolution is Resolution.RESOLVED:
                        bases.append(found.target)
            self._inherit_memo[key] = bases
        return self._inherit_memo[key]

    def _enclosing_class(self, path: str, source: str | None) -> str | None:
        symbols = self.index.symbols.get(path, {})
        while source:
            symbol = symbols.get(source)
            if symbol is None:
                return None
            if symbol.kind is SymbolKind.CLASS:
                return source
            source = symbol.parent
        return None

    def _infer(self, path: str, parts: list[str]) -> _Found | None:
        name = parts[-1]
        if len(name) < 3 or name in COMMON_NAMES:
            return None
        if len(parts) == 1:
            kinds = {SymbolKind.FUNCTION, SymbolKind.CLASS}
            top_level_only = True
        else:
            kinds = {SymbolKind.METHOD}
            top_level_only = False
        matches = [
            (p, s)
            for p, s in self.index.by_name.get(name, [])
            if s.kind in kinds and (s.parent is None or not top_level_only)
        ]
        if len(matches) != 1:
            return None
        match_path, symbol = matches[0]
        return _Found((match_path, symbol.qualified_name), Resolution.INFERRED, "unique_name")

    # -- output -------------------------------------------------------------------

    def run(self) -> list[Relationship]:
        out: dict[tuple[object, ...], Relationship] = {}

        def keep(rel: Relationship) -> None:
            external = rel.target_name if rel.target_path is None else None
            key = (rel.kind, rel.source_path, rel.source_symbol, rel.target_path,
                   rel.target_symbol, external)  # fmt: skip
            existing = out.get(key)
            if existing is None or rel.resolution.rank > existing.resolution.rank:
                out[key] = rel

        for facts in self.index.files.values():
            go = facts.language == "go"
            used: dict[str, set[str]] = defaultdict(set)  # Go: package dir -> files used
            if not go:
                for rel in self._import_relationships(facts):
                    keep(rel)
            for ref in facts.references:
                if ref.kind not in _REFERENCE_KINDS:
                    continue  # attribute types inform resolution; they are not links
                found = (
                    self._go_reference(facts.path, ref)
                    if go
                    else self.resolve_reference(facts.path, ref)
                )
                if found is None:
                    continue
                if go and found.method == "import_binding":
                    used[_dirname(found.target[0])].add(found.target[0])
                target_path, target_symbol = found.target
                if target_path == facts.path and target_symbol == ref.source:
                    continue  # recursion
                keep(
                    Relationship(
                        kind=_REFERENCE_KINDS[ref.kind],
                        source_path=facts.path,
                        source_symbol=ref.source,
                        target_path=target_path,
                        target_symbol=target_symbol,
                        target_name=ref.target,
                        resolution=found.resolution,
                        method=found.method,
                        line=ref.line,
                    )
                )
            if go:
                for rel in self._go_import_relationships(facts, used):
                    keep(rel)
        relationships = list(out.values())
        relationships.extend(self._naming_tests(relationships))
        relationships.sort(
            key=lambda r: (r.source_path, r.line or 0, r.kind, r.target_path or "", r.target_name)
        )
        return relationships

    def _import_relationships(self, facts: FileFacts) -> Iterable[Relationship]:
        python = facts.language == "python"
        if not python and facts.language not in _TS_LANGUAGES:
            return
        for ref in facts.imports:
            module = self.resolve_module(facts.path, facts.language, ref.module)
            spec = ref.module
            target_symbol: str | None = None
            if python and ref.name not in (None, "*"):
                sub = self.resolve_module(
                    facts.path, "python", _python_join(ref.module, ref.name or "")
                )
                if sub.path is not None:
                    module, spec = sub, _python_join(ref.module, ref.name or "")
            if (
                module.path is not None
                and ref.name not in (None, "*")
                and module.path.endswith((".py", *_TS_EXTENSIONS))
            ):
                found = self.find_export(module.path, ref.name or "")
                if found is not None and found.target[1] is not None:
                    target_symbol = found.target[1]
                    if found.target[0] != module.path:
                        # Re-exported: point at the definition, which is what the code uses.
                        yield Relationship(
                            RelationKind.IMPORTS, facts.path, None, found.target[0],
                            target_symbol, spec, _weakest(module.resolution, found.resolution),
                            "reexport", ref.line,
                        )  # fmt: skip
                        continue
            yield Relationship(
                kind=RelationKind.IMPORTS,
                source_path=facts.path,
                source_symbol=None,
                target_path=module.path,
                target_symbol=target_symbol,
                target_name=spec,
                resolution=module.resolution,
                method=module.method,
                line=ref.line,
            )

    def _naming_tests(self, relationships: Sequence[Relationship]) -> list[Relationship]:
        """Link test files to the file they are named after, when no import links them."""
        linked: dict[str, set[str]] = defaultdict(set)
        for rel in relationships:
            if rel.target_path is not None:
                linked[rel.source_path].add(rel.target_path)
        by_stem: dict[str, list[str]] = defaultdict(list)
        code = [f for f in self.index.files.values() if f.language and f.symbols]
        for facts in code:
            if not is_test_path(facts.path):
                by_stem[PurePosixPath(facts.path).stem].append(facts.path)
        results: list[Relationship] = []
        for facts in self.index.files.values():
            if not facts.language or not is_test_path(facts.path):
                continue
            stem = _tested_stem(facts.path)
            same_language = [
                c for c in by_stem.get(stem or "", [])
                if _family(self.index.files[c].language) == _family(facts.language)
            ]  # fmt: skip
            candidates = [c for c in same_language if c not in linked[facts.path]]
            if not stem or not candidates:
                continue
            if any(c in linked[facts.path] for c in same_language):
                continue  # already linked to a same-named file by an import
            scored = sorted(((_shared_dirs(facts.path, c), c) for c in candidates), reverse=True)
            if len(scored) > 1 and scored[0][0] == scored[1][0]:
                continue  # ambiguous: do not guess
            target = scored[0][1]
            results.append(
                Relationship(
                    RelationKind.TESTS, facts.path, None, target, None,
                    PurePosixPath(target).name, Resolution.INFERRED, "naming_convention", None,
                )
            )  # fmt: skip
        return results


# -- helpers ------------------------------------------------------------------------------


def _family(language: str | None) -> str | None:
    return "ts" if language in _TS_LANGUAGES else language


def _weaker(found: _Found, resolution: Resolution, method: str) -> _Found:
    return _Found(found.target, _weakest(found.resolution, resolution), method)


def _weakest(a: Resolution, b: Resolution) -> Resolution:
    return a if a.rank <= b.rank else b


def _python_join(module: str, name: str) -> str:
    return module + name if module.endswith(".") else f"{module}.{name}"


def _go_package_name(spec: str) -> str:
    """Conventional package name for an import path: ``gopkg.in/yaml.v3`` → yaml,
    ``example.com/x/v2`` → x, ``github.com/a/go-json`` → json."""
    parts = [p for p in spec.split("/") if p]
    name = parts[-1] if parts else spec
    if re.fullmatch(r"v\d+", name) and len(parts) > 1:
        name = parts[-2]
    name = re.sub(r"\.v\d+$", "", name).removeprefix("go-").removesuffix("-go")
    return name.replace("-", "_").replace(".", "_")


def _dirname(path: str) -> str:
    return posixpath.dirname(path)


def _join_path(directory: str, name: str) -> str:
    return f"{directory}/{name}" if directory else name


def _join(directory: str, relative: str) -> str | None:
    """Normalised project-relative path; None if it escapes the project."""
    joined = posixpath.normpath(posixpath.join(directory or ".", relative))
    if joined == "..":
        return None
    if joined.startswith("../") or joined.startswith("/"):
        return None
    return "" if joined == "." else joined


def _match_pattern(pattern: str, spec: str) -> str | None:
    if "*" not in pattern:
        return "" if pattern == spec else None
    prefix, _, suffix = pattern.partition("*")
    if spec.startswith(prefix) and spec.endswith(suffix) and len(spec) >= len(prefix) + len(suffix):
        return spec[len(prefix) : len(spec) - len(suffix)]
    return None


def _match_package(
    spec: str, packages: Sequence[WorkspacePackage]
) -> tuple[WorkspacePackage, str] | None:
    for package in sorted(packages, key=lambda p: -len(p.name)):
        if spec == package.name:
            return package, ""
        if spec.startswith(package.name + "/"):
            return package, spec[len(package.name) + 1 :]
    return None


def _dist_to_src(entry: str) -> str | None:
    parts = entry.split("/")
    if "dist" not in parts:
        return None
    parts[parts.index("dist")] = "src"
    stem = "/".join(parts)
    for ext in (".d.mts", ".d.cts", ".d.ts", ".mjs", ".cjs", ".js", ".mts", ".cts"):
        if stem.endswith(ext):
            return stem[: -len(ext)]
    return stem


def _common_prefix(a: str, b: str) -> int:
    count = 0
    for x, y in zip(a.split("/"), b.split("/"), strict=False):
        if x != y:
            break
        count += 1
    return count


_TEST_AFFIXES = re.compile(r"^test_|_test$|\.(test|spec)$|_spec$")


def _tested_stem(path: str) -> str | None:
    stem = PurePosixPath(path).stem
    stripped = _TEST_AFFIXES.sub("", stem)
    return stripped if stripped and stripped != stem else None


def _shared_dirs(a: str, b: str) -> int:
    """Directory names two paths share (tests/billing/x vs src/billing/y → 1)."""
    return len(set(PurePosixPath(a).parent.parts) & set(PurePosixPath(b).parent.parts))
