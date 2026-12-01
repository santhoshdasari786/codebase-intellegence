"""Repositories, versions and jobs as the services see them."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

SourceType = Literal["github", "zip"]
RepositoryState = Literal["queued", "indexing", "ready", "failed"]
VersionStatus = Literal["staging", "current"]
JobKind = Literal["index", "reindex"]
JobState = Literal["queued", "running", "succeeded", "failed", "cancelled"]
Stage = Literal[
    "fetching", "extracting", "discovering", "analysing", "chunking", "embedding", "publishing"
]
SkipReason = Literal[
    "vcs",
    "dependency_dir",
    "build_output",
    "binary",
    "generated",
    "minified",
    "ignored",
    "secret_file",
    "too_large",
    "encoding",
    "lfs_pointer",
    "link",
]
FileKind = Literal["source", "test", "docs", "config", "manifest", "other"]
FileStatus = Literal["indexed", "skipped"]
ParseStatus = Literal["parsed", "partial", "not_parsed"]


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class RepositoryRecord(_Record):
    id: UUID
    name: str
    source_type: SourceType
    source_key: str
    source_url: str | None = None
    ref: str | None = None
    current_version_id: int | None = None
    delete_requested_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class VersionSummaryData(_Record):
    """What indexing found, stored with the version."""

    languages: dict[str, int] = Field(default_factory=dict)
    files_indexed: int = 0
    skipped: dict[SkipReason, int] = Field(default_factory=dict[SkipReason, int])
    symbols: int = 0
    endpoints: int = 0
    dependencies: int = 0
    redactions: int = 0
    parse_problems: int = 0
    suggested_questions: list[str] = Field(default_factory=list, max_length=4)


class VersionRecord(_Record):
    id: int
    repository_id: UUID
    status: VersionStatus
    revision: str
    embedding_model: str
    embedding_dimensions: int
    indexed_at: datetime | None = None
    summary: VersionSummaryData = Field(default_factory=VersionSummaryData)


class JobRecord(_Record):
    id: UUID
    repository_id: UUID
    version_id: int | None = None
    kind: JobKind
    status: JobState
    stage: Stage | None = None
    progress_done: int = 0
    progress_total: int = 0
    error_code: str | None = None
    error_message: str | None = None
    error_details: dict[str, str | int] = Field(default_factory=dict)
    trace_id: str
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None


class RepositoryDetail(_Record):
    """A repository with its published version and its newest job."""

    repository: RepositoryRecord
    current_version: VersionRecord | None = None
    latest_job: JobRecord | None = None

    @property
    def state(self) -> RepositoryState:
        if self.current_version is not None:
            return "ready"
        job = self.latest_job
        if job is not None and job.status == "queued":
            return "queued"
        if job is not None and job.status == "running":
            return "indexing"
        return "failed"


class RepositoryPage(_Record):
    items: list[RepositoryDetail]
    next_cursor: str | None = None


class IndexedFile(_Record):
    """A file as stored. Skipped files keep their reason but no content."""

    path: str
    status: FileStatus
    skip_reason: SkipReason | None = None
    language: str | None = None
    kind: FileKind
    size_bytes: int
    line_count: int | None = None
    content: str | None = None
    redaction_count: int = 0
    parse_status: ParseStatus = "not_parsed"


class SkippedFileRecord(_Record):
    path: str
    reason: SkipReason


class SkippedFilePage(_Record):
    items: list[SkippedFileRecord]
    next_cursor: str | None = None
