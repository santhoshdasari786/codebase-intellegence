from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.analysis.dependencies.imports import Resolution
from app.analysis.dependencies.manifests import Ecosystem, Scope


class _Schema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Dependency(_Schema):
    id: UUID
    name: str
    ecosystem: Ecosystem
    constraint: str | None
    scope: Scope
    manifest_path: str
    manifest_file_id: UUID
    line_start: int | None
    line_end: int | None


class ImportRef(_Schema):
    # The file that holds the import line.
    file_id: UUID
    path: str
    line_start: int
    line_end: int
    raw_target: str
    resolution: Resolution
    # The file imported, when it is part of the repository.
    target_file_id: UUID | None
    target_path: str | None


class Relationships(_Schema):
    imports: list[ImportRef]
    imported_by: list[ImportRef]
