"""What can be read from the published version of a repository."""

from pydantic import BaseModel, ConfigDict

from app.analysis.dependencies.imports import Resolution
from app.analysis.dependencies.manifests import Ecosystem, Scope
from app.analysis.endpoints.models import Framework
from app.analysis.parsers.base import SymbolKind
from app.repositories.models import ParseStatus


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FileNodeRecord(_Record):
    id: str
    path: str
    language: str | None
    parse_status: ParseStatus


class SymbolRecord(_Record):
    id: str
    name: str
    qualified_name: str
    kind: SymbolKind
    file_id: str
    path: str
    line_start: int
    line_end: int


class FileDetailRecord(FileNodeRecord):
    content: str
    line_count: int
    redaction_count: int
    symbols: list[SymbolRecord]


class EndpointRecord(_Record):
    id: str
    framework: Framework
    method: str
    path: str
    resolved: bool
    handler: str | None
    file_id: str
    file_path: str
    line_start: int
    line_end: int


class DependencyRecord(_Record):
    id: str
    name: str
    ecosystem: Ecosystem
    constraint: str | None
    scope: Scope
    manifest_path: str
    manifest_file_id: str
    line_start: int | None
    line_end: int | None


class ImportRecord(_Record):
    # The file that holds the import line.
    file_id: str
    path: str
    line_start: int
    line_end: int
    raw_target: str
    resolution: Resolution
    # The file imported, when it is part of the repository.
    target_file_id: str | None
    target_path: str | None


class RecordPage[T](_Record):
    items: list[T]
    next_cursor: str | None
