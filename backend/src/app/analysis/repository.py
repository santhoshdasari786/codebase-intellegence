"""Analyse the files of one repository: each file on its own, then the links between them."""

from collections.abc import Callable, Iterable

from pydantic import BaseModel, ConfigDict, Field

from app.analysis.dependencies.imports import ImportEdge, ImportResolver
from app.analysis.dependencies.manifests import FoundDependency, read_manifest
from app.analysis.endpoints.express import express_routes
from app.analysis.endpoints.link import FoundEndpoint, link_endpoints
from app.analysis.endpoints.models import RouteFacts
from app.analysis.endpoints.python import python_routes
from app.analysis.parsers import PARSED_LANGUAGES, parse_source
from app.analysis.parsers.base import ParsedImport, ParsedSymbol
from app.core.logging import get_logger
from app.repositories.models import FileKind, ParseStatus


class SourceFile(BaseModel):
    model_config = ConfigDict(frozen=True)

    path: str
    language: str
    kind: FileKind
    content: str


class RepositoryAnalysis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Only files with symbols appear.
    symbols: dict[str, list[ParsedSymbol]] = Field(default_factory=dict[str, list[ParsedSymbol]])
    imports: list[ImportEdge] = Field(default_factory=list[ImportEdge])
    dependencies: list[FoundDependency] = Field(default_factory=list[FoundDependency])
    endpoints: list[FoundEndpoint] = Field(default_factory=list[FoundEndpoint])
    # Parse status of every manifest and every file in a parsed language.
    statuses: dict[str, ParseStatus] = Field(default_factory=dict[str, ParseStatus])

    @property
    def parse_problems(self) -> int:
        return sum(status != "parsed" for status in self.statuses.values())


def analyse_files(
    files: Iterable[SourceFile], on_file: Callable[[int], None] | None = None
) -> RepositoryAnalysis:
    """Analyse every file. One that cannot be handled is marked and passed over.

    `on_file` is called after each file with the number done; it may raise to stop.
    """

    result = RepositoryAnalysis()
    paths: set[str] = set()
    imports: list[tuple[str, ParsedImport]] = []
    routes: dict[str, RouteFacts] = {}

    for done, file in enumerate(files, 1):
        paths.add(file.path)
        try:
            if file.kind == "manifest":
                manifest = read_manifest(file.path, file.content)
                result.dependencies.extend(manifest.dependencies)
                result.statuses[file.path] = "not_parsed" if manifest.problem else "parsed"
                if manifest.problem:
                    get_logger(__name__).warning(
                        "analysis.manifest_problem", path=file.path, problem=manifest.problem
                    )
            elif file.language in PARSED_LANGUAGES:
                parsed = parse_source(file.path, file.content)
                result.statuses[file.path] = parsed.parse_status
                if parsed.symbols:
                    result.symbols[file.path] = parsed.symbols
                imports.extend((file.path, item) for item in parsed.imports)
                routes[file.path] = (
                    python_routes(file.content)
                    if file.language == "python"
                    else express_routes(file.path, file.content)
                )
        except Exception as error:
            # The type only: a message could quote the file.
            result.statuses[file.path] = "not_parsed"
            get_logger(__name__).warning(
                "analysis.file_problem", path=file.path, error=type(error).__name__
            )
        if on_file is not None:
            on_file(done)

    resolver = ImportResolver(paths, result.dependencies)
    for path, item in imports:
        result.imports.extend(resolver.resolve(path, item))
    result.endpoints = link_endpoints(routes, resolver.find_module)
    return result
