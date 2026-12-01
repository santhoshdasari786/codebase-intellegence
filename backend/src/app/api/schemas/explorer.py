from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.analysis.parsers.base import SymbolKind
from app.repositories.models import ParseStatus, SkipReason


class _Schema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SkippedFile(_Schema):
    path: str
    reason: SkipReason


class FileNode(_Schema):
    id: UUID
    path: str
    language: str | None
    parse_status: ParseStatus


class FileTree(_Schema):
    # At most the indexable file limit, so it is not paged.
    files: list[FileNode]


class Symbol(_Schema):
    id: UUID
    name: str
    qualified_name: str
    kind: SymbolKind
    file_id: UUID
    path: str
    line_start: int
    line_end: int


class FileDetail(FileNode):
    content: str
    line_count: int
    redaction_count: int
    symbols: list[Symbol]
