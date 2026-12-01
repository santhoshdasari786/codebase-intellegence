"""Decide which extracted files are indexed, and prepare their redacted content."""

import os
import re
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

from pathspec import GitIgnoreSpec
from pydantic import BaseModel, ConfigDict

from app.core.errors import AppError, ErrorCode
from app.ingestion.languages import detect_language, file_kind, is_manifest
from app.ingestion.redaction import is_secret_file, redact
from app.jobs.stop import StopSignal
from app.repositories.models import IndexedFile, SkipReason
from app.sources.zip import limit_error

BINARY_CHECK_BYTES = 8 * 1024
MINIFIED_MIN_BYTES = 5 * 1024
MINIFIED_AVERAGE_LINE = 200
MINIFIED_LONGEST_LINE = 5_000
GENERATED_MARKER_LINES = 5

_VCS = frozenset({".git", ".hg", ".svn"})
_DEPENDENCY_FOLDERS = frozenset(
    {"node_modules", "bower_components", "vendor", ".venv", "venv", "site-packages",
     "__pypackages__"}
)  # fmt: skip
_BUILD_FOLDERS = frozenset(
    {"dist", "build", "out", "target", ".next", "coverage", "__pycache__", ".pytest_cache",
     ".mypy_cache", ".ruff_cache"}
)  # fmt: skip
_GENERATED_NAMES = re.compile(
    r"^(package-lock\.json|yarn\.lock|pnpm-lock\.yaml|uv\.lock|poetry\.lock)$"
    r"|\.min\.(js|css)$|\.map$|_pb2\.py$|\.generated\.[^.]+$"
)
_GENERATED_MARKERS = ("@generated", "code generated", "do not edit", "auto-generated")
_MINIFIABLE = (".js", ".ts", ".css", ".json")
# Nested archives are never opened.
_ARCHIVES = (".zip", ".jar", ".war", ".whl", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar", ".tar")
_LFS_POINTER = "version https://git-lfs.github.com/spec/"


class DiscoveryLimits(BaseModel):
    model_config = ConfigDict(frozen=True)

    max_file_bytes: int
    max_indexable_files: int


class _IgnoreRules:
    """The repository's own ignore files; those in sub-folders apply below their folder."""

    def __init__(self, root: Path, max_bytes: int) -> None:
        self._root = root
        self._max_bytes = max_bytes
        self._specs: dict[tuple[str, ...], GitIgnoreSpec | None] = {}

    def _spec(self, folder: tuple[str, ...]) -> GitIgnoreSpec | None:
        if folder not in self._specs:
            path = self._root.joinpath(*folder, ".gitignore")
            spec = None
            if path.is_file() and not path.is_symlink() and path.stat().st_size <= self._max_bytes:
                try:
                    lines = path.read_text(encoding="utf-8-sig").splitlines()
                    spec = GitIgnoreSpec.from_lines(lines)
                except (UnicodeDecodeError, ValueError):
                    # An unreadable ignore file ignores nothing.
                    spec = None
            self._specs[folder] = spec
        return self._specs[folder]

    def _matches(self, parts: tuple[str, ...], is_folder: bool) -> bool:
        ignored = False
        for depth in range(len(parts)):
            spec = self._spec(parts[:depth])
            if spec is None:
                continue
            relative = "/".join(parts[depth:]) + ("/" if is_folder else "")
            decision = spec.check_file(relative).include
            # Deeper files override shallower ones.
            if decision is not None:
                ignored = decision
        return ignored

    def ignores(self, parts: tuple[str, ...]) -> bool:
        # As in git, nothing inside an ignored folder can be brought back.
        for end in range(1, len(parts)):
            if self._matches(parts[:end], is_folder=True):
                return True
        return self._matches(parts, is_folder=False)


def list_paths(root: Path, links: list[str]) -> list[str]:
    """Every file below `root`, plus the links that were not extracted, in path order."""

    paths = set(links)
    for folder, folder_names, file_names in os.walk(root, followlinks=False):
        base = Path(folder)
        linked_folders = [name for name in folder_names if (base / name).is_symlink()]
        for name in [*file_names, *linked_folders]:
            paths.add((base / name).relative_to(root).as_posix())
    return sorted(paths)


def _skipped(path: str, reason: SkipReason, size: int = 0) -> IndexedFile:
    return IndexedFile(
        path=path, status="skipped", skip_reason=reason, kind=file_kind(path), size_bytes=size
    )


def _folder_reason(folders: tuple[str, ...]) -> SkipReason | None:
    for name in folders:
        if name in _VCS:
            return "vcs"
        if name in _DEPENDENCY_FOLDERS:
            return "dependency_dir"
        if name in _BUILD_FOLDERS:
            return "build_output"
    return None


def _is_minified(path: str, text: str, size: int) -> bool:
    if not path.lower().endswith(_MINIFIABLE):
        return False
    lines = text.split("\n")
    if lines and not lines[-1]:
        lines.pop()
    if max(map(len, lines), default=0) > MINIFIED_LONGEST_LINE:
        return True
    return size > MINIFIED_MIN_BYTES and len(text) / max(len(lines), 1) > MINIFIED_AVERAGE_LINE


def _read(root: Path, path: str, limits: DiscoveryLimits, ignore: _IgnoreRules) -> IndexedFile:
    parts = tuple(path.split("/"))
    file = root.joinpath(*parts)
    reason = _folder_reason(parts[:-1])
    if reason is not None:
        return _skipped(path, reason)
    size = file.stat().st_size
    name = parts[-1].lower()
    if is_secret_file(path):
        return _skipped(path, "secret_file", size)
    # Manifests are read even when an ignore rule matches.
    if not is_manifest(path) and ignore.ignores(parts):
        return _skipped(path, "ignored", size)
    if _GENERATED_NAMES.search(name):
        return _skipped(path, "generated", size)
    if size > limits.max_file_bytes:
        return _skipped(path, "too_large", size)
    data = file.read_bytes()
    if name.endswith(_ARCHIVES) or b"\x00" in data[:BINARY_CHECK_BYTES]:
        return _skipped(path, "binary", size)
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return _skipped(path, "encoding", size)
    if text.startswith(_LFS_POINTER):
        return _skipped(path, "lfs_pointer", size)
    text = text.replace("\r\n", "\n")
    head = "\n".join(text.split("\n", GENERATED_MARKER_LINES)[:GENERATED_MARKER_LINES]).lower()
    if any(marker in head for marker in _GENERATED_MARKERS):
        return _skipped(path, "generated", size)
    if _is_minified(path, text, size):
        return _skipped(path, "minified", size)
    content, redactions = redact(text)
    lines = content.count("\n") + (1 if content and not content.endswith("\n") else 0)
    return IndexedFile(
        path=path,
        status="indexed",
        language=detect_language(path),
        kind=file_kind(path),
        size_bytes=size,
        line_count=lines,
        content=content,
        redaction_count=redactions,
    )


def discover(
    root: Path, links: list[str], limits: DiscoveryLimits, stop: StopSignal
) -> Iterator[IndexedFile]:
    """Yield every file in path order.

    After the last one, raises if too many files, or none, can be indexed.
    """

    ignore = _IgnoreRules(root, limits.max_file_bytes)
    linked = set(links)
    indexable = 0
    skipped: Counter[SkipReason] = Counter()
    for path in list_paths(root, links):
        stop.check()
        if path in linked or root.joinpath(*path.split("/")).is_symlink():
            item = _skipped(path, "link")
        else:
            item = _read(root, path, limits, ignore)
        if item.skip_reason is not None:
            skipped[item.skip_reason] += 1
        else:
            indexable += 1
            # Keep counting past the limit so the error can say how many there are.
            if indexable > limits.max_indexable_files:
                continue
        yield item
    if indexable > limits.max_indexable_files:
        raise limit_error("max_indexable_files", limits.max_indexable_files, indexable)
    if indexable == 0:
        # The counts travel in the details; the interface words each reason.
        raise AppError(
            ErrorCode.NO_INDEXABLE_FILES,
            "No files could be indexed because every file was skipped."
            if skipped
            else "The repository has no files.",
            details={str(reason): count for reason, count in skipped.items()},
        )
