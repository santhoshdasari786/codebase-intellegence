"""Up to four starting questions, built by fixed rules from what was indexed."""

from collections import Counter
from pathlib import PurePosixPath

from app.analysis.repository import RepositoryAnalysis
from app.ingestion.languages import file_kind

MAX_QUESTIONS = 4
MAX_NAMED_DEPENDENCIES = 3
# Names longer than this make a question nobody would choose.
MAX_NAME_CHARS = 120


def _usable(name: str) -> bool:
    return 0 < len(name) <= MAX_NAME_CHARS and name.isprintable()


def _endpoint(analysis: RepositoryAnalysis) -> str | None:
    found = sorted(
        (e for e in analysis.endpoints if e.resolved and file_kind(e.file) != "test"),
        key=lambda e: (e.file, e.line_start),
    )
    for item in found:
        if _usable(item.path):
            return f"What does the {item.method} {item.path} endpoint do?"
    return None


def _central_file(analysis: RepositoryAnalysis) -> str | None:
    importers = {
        (edge.target_file, edge.file)
        for edge in analysis.imports
        if edge.target_file is not None and edge.target_file != edge.file
    }
    counts = Counter(
        target
        for target, _ in importers
        if PurePosixPath(target).name != "__init__.py" and _usable(target)
    )
    if not counts:
        return None
    path = min(counts, key=lambda target: (-counts[target], target))
    return f"What is {path} used for, and which files depend on it?"


def _definition(analysis: RepositoryAnalysis) -> str | None:
    for kind in ("class", "function"):
        found = [
            (symbol.line_start - symbol.line_end, path, symbol.line_start, symbol.qualified_name)
            for path, symbols in analysis.symbols.items()
            if file_kind(path) == "source"
            for symbol in symbols
            if symbol.kind == kind
            and not symbol.name.startswith("_")
            and _usable(symbol.qualified_name)
        ]
        if found:
            # The longest, then the first by path.
            return f"How does the {kind} {min(found)[3]} work?"
    return None


def _dependencies(analysis: RepositoryAnalysis) -> str | None:
    used = Counter(edge.dependency for edge in analysis.imports if edge.dependency is not None)
    ranked: dict[str, tuple[int, int]] = {}
    for index, item in enumerate(analysis.dependencies):
        if item.scope != "runtime" or not _usable(item.name):
            continue
        count, first = ranked.get(item.name, (0, index))
        ranked[item.name] = (count + used[index], first)
    names = sorted(ranked, key=lambda n: (-ranked[n][0], ranked[n][1]))[:MAX_NAMED_DEPENDENCIES]
    if not names:
        return None
    if len(names) == 1:
        return f"Where is the runtime dependency {names[0]} used?"
    listed = f"{', '.join(names[:-1])} and {names[-1]}"
    return f"Where are the runtime dependencies {listed} used?"


def suggest_questions(analysis: RepositoryAnalysis) -> list[str]:
    rules = (_endpoint, _central_file, _definition, _dependencies)
    found = (rule(analysis) for rule in rules)
    return [question for question in found if question is not None][:MAX_QUESTIONS]
