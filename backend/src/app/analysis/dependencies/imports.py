"""Resolve imports to a repository file, a declared package or the standard library."""

import posixpath
import sys
from pathlib import PurePosixPath
from typing import Literal

from packaging.utils import canonicalize_name
from pydantic import BaseModel, ConfigDict

from app.analysis.dependencies.manifests import Ecosystem, FoundDependency
from app.analysis.parsers.base import ParsedImport

Resolution = Literal["file", "package", "stdlib", "unresolved"]

# Import names that differ from the name of the package that provides them.
_PYTHON_PACKAGES = {
    "attr": "attrs", "bs4": "beautifulsoup4", "crypto": "pycryptodome", "cv2": "opencv-python",
    "dateutil": "python-dateutil", "dotenv": "python-dotenv", "git": "gitpython",
    "jose": "python-jose", "jwt": "pyjwt", "magic": "python-magic", "multipart": "python-multipart",
    "openssl": "pyopenssl", "pil": "pillow", "psycopg2": "psycopg2-binary", "serial": "pyserial",
    "sklearn": "scikit-learn", "yaml": "pyyaml",
}  # fmt: skip
_NODE_BUILTINS = frozenset(
    {
        "assert", "async_hooks", "buffer", "child_process", "cluster", "console", "constants",
        "crypto", "dgram", "diagnostics_channel", "dns", "domain", "events", "fs", "http", "http2",
        "https", "inspector", "module", "net", "os", "path", "perf_hooks", "process", "punycode",
        "querystring", "readline", "repl", "stream", "string_decoder", "timers", "tls",
        "trace_events", "tty", "url", "util", "v8", "vm", "wasi", "worker_threads", "zlib",
    }
)  # fmt: skip
_SCRIPT_ENDINGS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".d.ts", ".json")
_COMPILED_ENDINGS = (".js", ".jsx", ".mjs", ".cjs")


class ImportEdge(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    file: str
    raw_target: str
    resolution: Resolution
    target_file: str | None = None
    # Position in the list of dependencies.
    dependency: int | None = None
    line_start: int
    line_end: int


def _folders(path: str) -> tuple[str, ...]:
    return PurePosixPath(path).parts[:-1]


def _shared(first: tuple[str, ...], second: tuple[str, ...]) -> int:
    count = 0
    for a, b in zip(first, second, strict=False):
        if a != b:
            break
        count += 1
    return count


class ImportResolver:
    def __init__(self, files: set[str], dependencies: list[FoundDependency]) -> None:
        self._files = files
        self._dependencies = dependencies
        self._roots = self._python_roots()
        self._roots_with = self._index_roots()
        self._declared: dict[tuple[Ecosystem, str], list[int]] = {}
        for index, item in enumerate(dependencies):
            self._declared.setdefault((item.ecosystem, item.normalized_name), []).append(index)
        # Files in one folder importing the same module get the same answer.
        self._found: dict[tuple[tuple[str, ...], str, tuple[str, ...]], list[str]] = {}

    def _python_roots(self) -> list[tuple[str, ...]]:
        roots: set[tuple[str, ...]] = {()}
        packages = {_folders(path) for path in self._files if path.endswith("/__init__.py")}
        for path in self._files:
            folders = _folders(path)
            if PurePosixPath(path).name == "pyproject.toml":
                roots.add(folders)
            for end, name in enumerate(folders, 1):
                if name == "src":
                    roots.add(folders[:end])
        # The folder above a top-level package.
        roots.update(package[:-1] for package in packages if package[:-1] not in packages)
        return sorted(roots)

    def _index_roots(self) -> dict[str, list[tuple[str, ...]]]:
        """For each first name of a module, the roots that contain it."""

        roots = set(self._roots)
        found: dict[str, set[tuple[str, ...]]] = {}
        for path in self._files:
            parts = PurePosixPath(path).parts
            for end in range(len(parts)):
                if parts[:end] in roots:
                    name = parts[end].split(".", 1)[0]
                    found.setdefault(name, set()).add(parts[:end])
        return {name: sorted(holders) for name, holders in found.items()}

    def _module(self, parts: tuple[str, ...]) -> str | None:
        base = "/".join(parts)
        candidates = [f"{base}.py", f"{base}.pyi"] if base else []
        candidates.append(f"{base}/__init__.py" if base else "__init__.py")
        return next((c for c in candidates if c in self._files), None)

    def _python_targets(self, base: tuple[str, ...], names: list[str]) -> list[str]:
        """The files an import of `base` (taking `names`) reaches."""

        targets: list[str] = []
        whole_module = not names
        for name in names:
            submodule = self._module((*base, name))
            if submodule is None:
                whole_module = True
            else:
                targets.append(submodule)
        module = self._module(base)
        if whole_module and module is not None:
            targets.append(module)
        return list(dict.fromkeys(targets))

    def _find_python(self, importer: str, target: str, names: list[str]) -> list[str]:
        folders = _folders(importer)
        key = (folders, target, tuple(names))
        if key not in self._found:
            self._found[key] = self._search_python(folders, target, names)
        return self._found[key]

    def _search_python(self, folders: tuple[str, ...], target: str, names: list[str]) -> list[str]:
        if target.startswith("."):
            rest = target.lstrip(".")
            up = len(target) - len(rest) - 1
            if up > len(folders):
                return []
            base = folders[: len(folders) - up]
            return self._python_targets((*base, *rest.split(".")) if rest else base, names)
        parts = tuple(target.split("."))
        # Only a root holding the first name can match; the closest is tried first.
        candidates = self._roots_with.get(parts[0], [])
        for root in sorted(candidates, key=lambda r: -_shared(r, folders)):
            if found := self._python_targets((*root, *parts), names):
                return found
        # A script can import its neighbours, but not in place of the standard library.
        if parts[0] not in sys.stdlib_module_names:
            return self._python_targets((*folders, *parts), names)
        return []

    def _find_script(self, importer: str, target: str) -> str | None:
        if not target.startswith((".", "/")):
            return None
        base = "" if target.startswith("/") else "/".join(_folders(importer))
        path = posixpath.normpath(posixpath.join(base, target.lstrip("/")))
        if path == ".." or path.startswith("../"):
            return None
        path = "" if path == "." else path
        candidates = [path, *(f"{path}{ending}" for ending in _SCRIPT_ENDINGS)]
        # TypeScript sources are often imported by the name of the compiled file.
        for ending in _COMPILED_ENDINGS:
            if path.endswith(ending):
                stem = path.removesuffix(ending)
                candidates += [f"{stem}.ts", f"{stem}.tsx"]
        prefix = f"{path}/" if path else ""
        candidates += [f"{prefix}index{ending}" for ending in _SCRIPT_ENDINGS]
        return next((c for c in candidates if c in self._files), None)

    def find_module(self, importer: str, target: str) -> str | None:
        """The repository file a module name refers to, if any."""

        if importer.endswith(".py"):
            found = self._find_python(importer, target, [])
            return found[0] if found else None
        return self._find_script(importer, target)

    def _dependency(self, importer: str, ecosystem: Ecosystem, name: str) -> int | None:
        """The declaration from the manifest nearest to the importing file."""

        folders = _folders(importer)
        matches = self._declared.get((ecosystem, name))
        if not matches:
            return None

        def closeness(index: int) -> tuple[int, int, int]:
            item = self._dependencies[index]
            manifest = _folders(item.manifest)
            return (
                _shared(manifest, folders),
                -len(manifest),
                item.scope == "runtime",
            )

        return max(matches, key=closeness)

    def resolve(self, importer: str, item: ParsedImport) -> list[ImportEdge]:
        def edge(
            resolution: Resolution, target: str | None = None, dependency: int | None = None
        ) -> ImportEdge:
            return ImportEdge(
                file=importer,
                raw_target=item.target,
                resolution=resolution,
                target_file=target,
                dependency=dependency,
                line_start=item.line_start,
                line_end=item.line_end,
            )

        if not item.literal:
            return [edge("unresolved")]
        if importer.endswith(".py"):
            if files := self._find_python(importer, item.target, item.names):
                return [edge("file", file) for file in files]
            top = item.target.split(".", 1)[0]
            if not top:
                return [edge("unresolved")]
            if top in sys.stdlib_module_names:
                return [edge("stdlib")]
            name = canonicalize_name(_PYTHON_PACKAGES.get(top.lower(), top))
            index = self._dependency(importer, "pypi", name)
        else:
            if file := self._find_script(importer, item.target):
                return [edge("file", file)]
            if item.target.startswith((".", "/")):
                return [edge("unresolved")]
            pieces = item.target.split("/")
            scoped = item.target.startswith("@") and len(pieces) > 1
            name = "/".join(pieces[:2] if scoped else pieces[:1]).lower()
            if item.target.startswith("node:") or name in _NODE_BUILTINS:
                return [edge("stdlib")]
            index = self._dependency(importer, "npm", name)
        if index is None:
            return [edge("unresolved")]
        return [edge("package", dependency=index)]
