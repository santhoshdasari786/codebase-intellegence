"""Declared dependencies from `pyproject.toml`, requirements files and `package.json`.

Manifests are only read. An invalid one is reported and never stops indexing.
"""

import json
import re
import tomllib
from collections.abc import Iterator
from pathlib import PurePosixPath
from typing import Literal, cast

from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name
from pydantic import BaseModel, ConfigDict, Field

Ecosystem = Literal["pypi", "npm"]
Scope = Literal["runtime", "development", "optional", "peer"]

_NPM_SECTIONS: dict[str, Scope] = {
    "dependencies": "runtime",
    "devDependencies": "development",
    "optionalDependencies": "optional",
    "peerDependencies": "peer",
}
_TABLE_HEADER = re.compile(r"^\s*\[\s*([^\[\]]+?)\s*\]\s*(?:#.*)?$")
_COMMENT = re.compile(r"(?:^|\s)#.*$")
_URL = re.compile(r"^(?:git\+|hg\+|svn\+|bzr\+|https?://|file:)")
_EGG = re.compile(r"[#&]egg=([A-Za-z0-9._-]+)")
_JSON_PIECE = re.compile(r'"(?:\\.|[^"\\\n])*"|[{}\[\]:,]|\n|[^\s{}\[\]:,"]+')


class FoundDependency(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    normalized_name: str
    ecosystem: Ecosystem
    constraint: str | None = None
    scope: Scope
    manifest: str
    line_start: int | None = None
    line_end: int | None = None


class ManifestResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    dependencies: list[FoundDependency] = Field(default_factory=list[FoundDependency])
    problem: str | None = None


class _Invalid(ValueError):
    pass


def _table(value: object, name: str) -> dict[str, object]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise _Invalid(f"{name} is not a table")
    return cast("dict[str, object]", value)


def _list(value: object, name: str) -> list[object]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise _Invalid(f"{name} is not a list")
    return cast("list[object]", value)


class _TomlLines:
    """Finds the line of an entry, which the TOML reader does not report."""

    def __init__(self, content: str) -> None:
        self.lines = content.split("\n")
        self.tables: dict[str, tuple[int, int]] = {}
        name, start = "", 0
        for number, line in enumerate(self.lines):
            header = _TABLE_HEADER.match(line)
            if header:
                self.tables.setdefault(name, (start, number))
                name = header.group(1).replace('"', "").replace("'", "").replace(" ", "")
                start = number
        self.tables.setdefault(name, (start, len(self.lines)))
        self.used: set[int] = set()
        # Where each table's last entry was found; entries are usually in order.
        self._after: dict[str, int] = {}

    def _search(self, table: str, matches: "re.Pattern[str]") -> int | None:
        start, end = self.tables.get(table, (0, len(self.lines)))
        resume = max(self._after.get(table, start), start)
        for first, last in ((resume, end), (start, resume), (0, len(self.lines))):
            for number in range(first, last):
                if number not in self.used and matches.search(self.lines[number]):
                    self.used.add(number)
                    self._after[table] = number + 1
                    return number + 1
        return None

    def entry(self, table: str, value: str) -> int | None:
        quoted = re.escape(value)
        return self._search(table, re.compile(f"\"{quoted}\"|'{quoted}'"))

    def key(self, table: str, name: str) -> int | None:
        if f"{table}.{name}" in self.tables:
            return self.tables[f"{table}.{name}"][0] + 1
        return self._search(table, re.compile(rf"^\s*[\"']?{re.escape(name)}[\"']?\s*="))


def _from_requirement(
    text: str, manifest: str, scope: Scope, start: int | None, end: int | None
) -> FoundDependency:
    requirement = Requirement(text)
    constraint = f"@ {requirement.url}" if requirement.url else str(requirement.specifier)
    return FoundDependency(
        name=requirement.name,
        normalized_name=canonicalize_name(requirement.name),
        ecosystem="pypi",
        constraint=constraint or None,
        scope=scope,
        manifest=manifest,
        line_start=start,
        line_end=end,
    )


def _pyproject(path: str, content: str) -> ManifestResult:
    data: dict[str, object] = tomllib.loads(content)
    lines = _TomlLines(content)
    found: list[FoundDependency] = []
    problems: list[str] = []

    def requirements(values: object, table: str, scope: Scope, label: str) -> None:
        for value in _list(values, label):
            if isinstance(value, dict):
                continue  # A dependency group that includes another group.
            if not isinstance(value, str):
                raise _Invalid(f"{label} holds something other than text")
            line = lines.entry(table, value)
            try:
                found.append(_from_requirement(value, path, scope, line, line))
            except InvalidRequirement:
                problems.append(f"unreadable requirement in {label}")

    project = _table(data.get("project"), "project")
    requirements(project.get("dependencies"), "project", "runtime", "project.dependencies")
    optional = _table(project.get("optional-dependencies"), "optional-dependencies")
    for group, values in optional.items():
        requirements(values, "project.optional-dependencies", "optional", group)
    for group, values in _table(data.get("dependency-groups"), "dependency-groups").items():
        requirements(values, "dependency-groups", "development", group)

    poetry = _table(_table(data.get("tool"), "tool").get("poetry"), "tool.poetry")
    sections: list[tuple[str, object, Scope]] = [
        ("tool.poetry.dependencies", poetry.get("dependencies"), "runtime")
    ]
    for group, values in _table(poetry.get("group"), "tool.poetry.group").items():
        scope: Scope = "runtime" if group == "main" else "development"
        sections.append(
            (
                f"tool.poetry.group.{group}.dependencies",
                _table(values, group).get("dependencies"),
                scope,
            )
        )
    sections.append(("tool.poetry.dev-dependencies", poetry.get("dev-dependencies"), "development"))
    for table, values, scope in sections:
        for name, value in _table(values, table).items():
            if name.lower() == "python":
                continue
            constraint = value if isinstance(value, str) else None
            optional_entry = False
            if isinstance(value, dict):
                details = cast("dict[str, object]", value)
                version = details.get("version")
                constraint = version if isinstance(version, str) else None
                optional_entry = details.get("optional") is True
            line = lines.key(table, name)
            found.append(
                FoundDependency(
                    name=name,
                    normalized_name=canonicalize_name(name),
                    ecosystem="pypi",
                    constraint=constraint,
                    scope="optional" if optional_entry else scope,
                    manifest=path,
                    line_start=line,
                    line_end=line,
                )
            )
    return ManifestResult(dependencies=found, problem="; ".join(problems) or None)


def _logical_lines(content: str) -> Iterator[tuple[str, int, int]]:
    """Requirement lines with backslash continuations joined, and their line range."""

    buffer, start = "", 0
    for number, line in enumerate(content.split("\n"), 1):
        start = start or number
        if line.rstrip().endswith("\\"):
            buffer += line.rstrip()[:-1]
            continue
        yield buffer + line, start, number
        buffer, start = "", 0
    if buffer:
        yield buffer, start, content.count("\n") + 1


def _requirements(path: str, content: str) -> ManifestResult:
    name = PurePosixPath(path).stem.lower()
    scope: Scope = "development" if "dev" in name or "test" in name else "runtime"
    found: list[FoundDependency] = []
    problem = None
    for line, start, end in _logical_lines(content):
        text = _COMMENT.sub("", line).strip()
        # Options and local paths name no external package.
        if not text or text.startswith(("-", ".", "/")):
            continue
        if _URL.match(text):
            egg = _EGG.search(text)
            if egg:
                found.append(_from_requirement(f"{egg.group(1)} @ {text}", path, scope, start, end))
            continue
        try:
            found.append(_from_requirement(text.split(" --", 1)[0], path, scope, start, end))
        except InvalidRequirement:
            problem = f"unreadable requirement on line {start}"
    return ManifestResult(dependencies=found, problem=problem)


def _json_lines(content: str) -> dict[tuple[str, str], int]:
    """The line of each key one level below a top-level key."""

    found: dict[tuple[str, str], int] = {}
    keys: list[str] = []
    depth = 0
    line = 1
    pending: tuple[str, int] | None = None
    for match in _JSON_PIECE.finditer(content):
        piece = match.group()
        if piece == "\n":
            line += 1
        elif piece in ("{", "["):
            depth += 1
            pending = None
        elif piece in ("}", "]"):
            depth -= 1
            pending = None
        elif piece.startswith('"'):
            pending = (piece[1:-1], line)
        else:
            if piece == ":" and pending is not None:
                if depth == 1:
                    keys = [pending[0]]
                elif depth == 2 and keys:
                    found[keys[0], pending[0]] = pending[1]
            pending = None
    return found


def _package_json(path: str, content: str) -> ManifestResult:
    data = _table(json.loads(content), "package.json")
    positions = _json_lines(content)
    found: list[FoundDependency] = []
    for section, scope in _NPM_SECTIONS.items():
        for name, value in _table(data.get(section), section).items():
            line = positions.get((section, name))
            found.append(
                FoundDependency(
                    name=name,
                    normalized_name=name.lower(),
                    ecosystem="npm",
                    constraint=value if isinstance(value, str) else None,
                    scope=scope,
                    manifest=path,
                    line_start=line,
                    line_end=line,
                )
            )
    return ManifestResult(dependencies=found)


def read_manifest(path: str, content: str) -> ManifestResult:
    name = PurePosixPath(path).name.lower()
    try:
        if name == "pyproject.toml":
            return _pyproject(path, content)
        if name == "package.json":
            return _package_json(path, content)
        return _requirements(path, content)
    except (ValueError, RecursionError) as error:
        # TOML, JSON and shape errors are all `ValueError`.
        return ManifestResult(problem=f"invalid manifest: {type(error).__name__}")
