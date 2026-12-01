"""Requests and responses for repositories. See docs/reference/api.md."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.core.errors import ErrorBody, ErrorCode
from app.repositories.models import (
    JobKind,
    JobRecord,
    JobState,
    RepositoryDetail,
    RepositoryPage,
    RepositoryState,
    SkipReason,
    SourceType,
    Stage,
    VersionRecord,
)


class _Schema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Page[T](_Schema):
    items: list[T]
    next_cursor: str | None


class GitHubRepositoryCreate(_Schema):
    url: str = Field(max_length=2048, examples=["https://github.com/owner/repository"])
    ref: str | None = Field(default=None, max_length=255, description="Branch, tag or commit")


class JobStatus(_Schema):
    id: UUID
    kind: JobKind
    status: JobState
    stage: Stage | None
    progress_done: int
    progress_total: int
    error: ErrorBody | None

    @classmethod
    def from_record(cls, job: JobRecord) -> "JobStatus":
        error = None
        if job.error_code is not None:
            error = ErrorBody(
                code=ErrorCode(job.error_code),
                message=job.error_message or "",
                details=job.error_details,
                trace_id=job.trace_id,
            )
        return cls(
            id=job.id,
            kind=job.kind,
            status=job.status,
            stage=job.stage,
            progress_done=job.progress_done,
            progress_total=job.progress_total,
            error=error,
        )


class VersionSummary(_Schema):
    revision: str
    indexed_at: datetime
    languages: dict[str, int]
    files_indexed: int
    skipped: dict[SkipReason, int]
    symbols: int
    endpoints: int
    dependencies: int
    redactions: int
    parse_problems: int
    suggested_questions: list[str]

    @classmethod
    def from_record(cls, version: VersionRecord, indexed_at: datetime) -> "VersionSummary":
        return cls(
            revision=version.revision,
            indexed_at=indexed_at,
            **version.summary.model_dump(),
        )


class Repository(_Schema):
    id: UUID
    name: str
    source_type: SourceType
    source_url: str | None
    ref: str | None
    state: RepositoryState
    current: VersionSummary | None
    latest_job: JobStatus | None
    created_at: datetime

    @classmethod
    def from_detail(cls, detail: RepositoryDetail) -> "Repository":
        repository = detail.repository
        version = detail.current_version
        return cls(
            id=repository.id,
            name=repository.name,
            source_type=repository.source_type,
            source_url=repository.source_url,
            ref=repository.ref,
            state=detail.state,
            current=None
            if version is None or version.indexed_at is None
            else VersionSummary.from_record(version, version.indexed_at),
            latest_job=None
            if detail.latest_job is None
            else JobStatus.from_record(detail.latest_job),
            created_at=repository.created_at,
        )


def repository_page(page: RepositoryPage) -> Page[Repository]:
    return Page[Repository](
        items=[Repository.from_detail(item) for item in page.items],
        next_cursor=page.next_cursor,
    )
