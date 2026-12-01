from pydantic import BaseModel, ConfigDict, Field

from app.analysis.parsers.base import SymbolKind
from app.repositories.models import FileKind


class SearchFilters(BaseModel):
    """Limits a search can be given. They narrow within one version, never widen."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    languages: list[str] = Field(default_factory=list[str])
    path_prefix: str | None = None
    file_kinds: list[FileKind] = Field(default_factory=list[FileKind])
    symbol_kinds: list[SymbolKind] = Field(default_factory=list[SymbolKind])
